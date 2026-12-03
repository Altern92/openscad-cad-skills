<!-- RAG-passport: file=NEXT.md | skill=all | applies_to=[future-work, roadmap, known-gaps] | version=2026-11-29 | source=cleanup 2026-11-29 + Gemini/agent-reach research 2026-11-29 -->
# NEXT — work queue (as of 2026-11-29)

This file lists only open work. Done items and their history are archived:
[`docs/archive/NEXT_2026-11-29.md`](docs/archive/NEXT_2026-11-29.md) (P30–P42, audit A1–A10, flaky-suite
root cause) and [`docs/archive/NEXT_2026-11-27.md`](docs/archive/NEXT_2026-11-27.md) (P1–P29). Item IDs
cited in code, specs and `INCIDENTS.json` refer to those files.

**State:** edf7bec pushed and deployed (canonical 191/191): audit fixes A10–A14, A21. Open work: §4, §5; agent order in `bench/AGENT_WORK_QUEUE_2026-12-02.md`.

**Workflow for every code item:** `feature-loop`: Acceptance Criteria → maintainer approval → TDD →
fresh-context review → `scad-modeler/tests/run_all.sh` green in dev and via `~/.claude/skills` →
commit/push only with the maintainer's explicit yes → deploy with `scripts/deploy_to_canon.sh`. Every
new gate needs a negative case (a mutant that must FAIL). Every formula cites its primary source and has
an analytic reference case computed by us, never copied from an AI tool. When an item is done, mark it
`[x]` with the commit hash.

**Positioning (unchanged since 2026-11-27):** the OpenSCAD option with the strictest proof for
multi-part assemblies (every gate has a mutant that must FAIL). The main open-source competitor,
earthtojake/text-to-cad, has STEP, CalculiX FEA and OrcaSlicer slicing; do not compete on those.

Priority order: P49b → P37, then the long-term metal-machinery
track in §3 (P50 → P56 → P51 → P52 → P53 → P54 → P55 → P57 → P58 → P59). The rest only when needed.

---

## 1. New items (from the 2026-11-29 research)

Source: vault `Research/Runs/2026/2026-11-29-scad-modeler-tolimesnio-tobulinimo-galimyb-s.md`
(Gemini "Deeper analysis" plus agent-reach arXiv/GitHub search; numbers rechecked by hand).

- [x] **P43 Snap-fit cantilever.** ✅ 2026-11-29: `loads.json` `"snap"`, fixture `strength_snap_column`, 3 mutants. **Was:** `loads.json` `"snap"`: length L, root thickness h, width b,
  undercut y, lead-in angle α, friction μ, material. Strain ε = 3yh/(2L²) (constant section) ≤
  allowable strain (datasheet → FAIL, absent → WARN); deflection force F = bh³Ey/(4L³); mating force
  F·(μ + tanα)/(1 − μ·tanα). Allowable strain drops when the beam bends across layers (reuse the
  layer-direction rule in `check_strength.py`). Source: Bayer/Covestro "Snap-Fit Joints for Plastics"
  (open the PDF and cite the page). Oracle (our numbers): y 1.2, h 1.5 → L 15 gives ε 0.012, L 8
  gives ε 0.042.
- [x] **P44 Column buckling (Euler/Johnson).** ✅ 2026-11-29: `loads.json` `"column"` on mesh sections (smallest principal I), fixture `strength_snap_column`, 3 mutants. **Was:** `loads.json` `"column"`: axial force, length, end
  condition K (2 free-fixed, 1 pinned, 0.5 fixed-fixed); I_min and A from the mesh section along the
  load axis. Euler P = π²EI/(KL)² when slenderness KL/r ≥ √(2π²E/σy), else Johnson
  A(σy − σy²(KL/r)²/(4π²E)). Source: Shigley ch. 4. Oracle (our numbers): 4×4 mm PLA, L 120, E
  3500 MPa, K 1 → 51.2 N (K 0.5 → 204.7 N). Gemini's 140 N for this case was wrong; do not reuse it.
  Limit: infill lowers real I; state the solid-section assumption.
- [x] **P45 1D tolerance stack-up.** ✅ 2026-11-29: `check_stackup.py` + `stackup.json`, gate `stackup` in validate, fixture `stackup_chain`, 5 mutants. Limit: sizes declared, not measured on the mesh. **Was:** Along a declared chain (e.g. housing − bearing − spacer −
  bearing − circlip), add nominal sizes and tolerances: worst case G − Σtᵢ and RSS G − √Σtᵢ². FAIL
  when worst case < 0 on a sliding fit (WARN when only RSS ≥ 0). Tolerances from ISO 286
  (`check_fits.py`) plus the measured printer tolerance from `printer_profile.json` (never an invented
  FDM default). Oracle: gap 0.30, four parts ±0.15 → worst −0.30, RSS 0.00. Source: ASME Y14.5 /
  Drake, *Dimensioning and Tolerancing Handbook* (cite the page).
- [x] **P46 Operating temperature vs HDT.** ✅ 2026-11-29: `loads.json` `"thermal"`; `hdt_c` in materials.json from Bambu TDS V2.0 (PLA 57, PETG 69 °C; PLA's V3.0 sheet not read); fixture `strength_thermal`, 2 mutants. **Was:** `behavior.json` or `loads.json` `env_temp_c`; FAIL
  when T_env > HDT(0.45 MPa) − margin for the part's material. Needs HDT per material in
  `materials.json` from datasheets (ASTM D648 / ISO 75); materials without a datasheet HDT → NOT
  CHECKED, not a guess. Oracle: PLA at 50 °C next to a motor FAILs, PETG/ASA pass (with their
  datasheet values).
- [x] **P47 Horizontal round holes (teardrop).** ✅ 2026-11-29: the 45° rule already FAILed round holes and passes a teardrop; the FAIL now names a hole/arch roof and suggests the teardrop; fixture `printability_horizontal_hole`, 2 mutants. Open: Bambu Studio prints Ø4 without support (our rule is stricter); no primary source yet to relax it. **Was:** Takes over the P38 leftover rule. A hole whose axis
  lies in the bed plane needs a roof at ≤ 45° (teardrop or diamond) or a span the printer can bridge;
  otherwise the top sags and the shaft or bearing does not fit. Oracle: Ø4/Ø8/Ø12 round bores vs
  the same with a 45° teardrop roof. Check the bridge-span number against a primary source before
  using it (Gemini's 6–8 mm is unverified). Exception: a one-layer sacrificial membrane.
- [x] **P48 Slicer as a second oracle.** ✅ 2026-11-29: `slicer_oracle.py` (Bambu Studio CLI, profiles flattened, support on): AGREE / MISSED (exit 3) / STRICTER; fixture `slicer_oracle_stub` (stub slicer, runs in CI), 3 mutants; checked end-to-end on the real app. PrusaSlicer/Orca not wired. **Was:** Run PrusaSlicer or OrcaSlicer CLI (if installed; doctor
  reports it) on each part in its print orientation and compare its support volume, warnings and
  thin-wall messages with `check_printability.py`. Disagreements become fixtures. Optional gate:
  never required for validate to pass on a machine without a slicer. Check the CLI flags in each
  slicer's docs first.
- [x] **P49 Design-intent check (research).** ✅ 2026-11-29: `docs/research/2026-11-29-p49-cit-cad-gap.md`; gaps: coplanar, alignment, tangency, symmetry relations → P49b. **Was:** Idea from CIT-CAD (arXiv 2609.07434): extract the
  constraints actually present in the program (holes, counts, symmetry, Booleans) and compare them
  with the declared intent, beyond the `EXPECTED_*` dimensions we have. First step: read the paper
  and list which of its constraint types we cannot check yet. Related: Pointer-CAD v2 (arXiv
  2606.29301) on dimension-level accuracy.

- [x] **P49b Declared part relations.** ✅ 2026-11-29: `check_relations.py` (gate `relations`), fixture `relations_declared`, 8 semantic mutants. **Was:** `relations.json`: `coaxial`, `coplanar`, `parallel`, `perpendicular`, `symmetric` between parts, checked on positioned meshes (see the P49 research note). Catches a lid 0.3 mm proud, a bracket a few degrees off, an unmirrored left/right pair.

Considered, not planned: a bed-adhesion peel / tipping model (no primary-source formula found,
Gemini's model was ad hoc).

## 2. Carried over (still open)

- [ ] **P37 Public benchmark run.** Own bench done (`bench/`, 6/7 tasks). ✅ 2026-11-30 CSWA part:
  tasks `c1`–`c4` = the official CSWA practice exam's Tool Block Q3–Q6 (published masses 939.54 /
  1032.32 / 628.18 / 432.58 g), scored ±1 % on answer.json and on the mesh through the P42 mass gate
  (new `EXPECTED_MASS_TOL`, locked by `check_limits`); reference model `bench/cswa/tool_block.scad`
  within 0.005 % of all four, `bench/cswa/selftest.sh` shows a wrong O16 hole FAILs. See bench/README.md.
  **Open, needs a decision:** (1) the agent run on c1–c4 and (2) the public MUSE (arXiv 2605.28579) or
  Parametric CAD Bench v3 (arXiv 2611.02659) run. Both can run on the maintainer's Claude subscription
  with `claude -p` (`bench/run_bench.sh`), no paid API.
- [x] **P32 rest: bevel pitch-cone apex** ✅ 2026-11-30 (branch `audit-a6-a8-p32`): `gear_mesh` `"kind":"bevel"`
  with `"bevel_ref"` (each part's `bevel_gear(...)` call) renders the call at `anchor="apex"`, registers the
  part's tooth-tip hull line against it (matched by length, so the BOSL2 tip cone's ~0.1 mm miss of the pitch
  apex cancels) and FAILs when the apexes are > 0.1 mm apart. Fixture `p32_bevel_apex_fail` (0.000 mm on the
  correct pair, ±1 / 0.2 mm slides FAIL), mutant `p32_apex_unchecked`. Not done: undercut warning
  (z/cosγ < 2/sin²α, 17.1 at 20°; tanγ₁ = sinΣ/(cosΣ + z₂/z₁)); non-BOSL2 bevel gears stay NOT CHECKED.
- [x] **P38 rest.** ✅ 2026-11-30: sealed cavities (`TRAPPED VOLUME`, WARN fdm / FAIL `--process sla|sls`, 3.5 mm
  drain hole, Hubs), gaps between bodies in one STL (`IN-PLACE GAP`, 0.5/0.5/0.6 mm, JLC3DP + Hubs), thick sections
  (`--max-thick`, user value, inscribed ball); 3 fixtures, 6 mutants. Open: cavities vented only by a hole under
  3.5 mm pass; in-place gap is sampled (upper bound on curved joints); not checked against a real print.
- [x] **P41 rest.** ✅ 2026-11-30: `nut_at` + `nut_h` in fasteners.json (optional), FAIL below 2P past the nut
  (Bethune §6-11, Engineers Edge, NAVEDTRA 14014); fixture `fasteners_nut_protrusion_fail`, 2 mutants. Open: the nut
  is not checked against the parts (seat, nut inside material).
- [ ] **P31 rest: creep / relaxation.** Needs per-material creep data; `materials.json` has none.
  Researched 2026-11-30 (local untracked note `docs/research/2026-11-30-p31-creep-data.md`): no free primary long-term data for
  printed PLA/PETG (best: PETG 20 h, Stankevics 2025; PLA/PETG 168 h at 25 % strength, curves only, Amza
  2021). No check written. Next: get Alagheband 2025 (Eng. Fail. Anal. 182, 110120) or Romeijn 2022 (TTSP).
- [ ] **P24 rest (kinematics/strength).** `front_axle_v4` joint `type`/`dof`/`angle` (likely FAIL:
  upper ball 22.8°); 3 g landing `loads.json` on the arms. Spec:
  `docs/superpowers/specs/2026-11-18-p24-kinematics-strength-ac.md`. Needs the maintainer's RC data.
- [ ] **P25 rest (protected laws).** `limits.lock` for the RC projects (needs the maintainer's quote);
  property-based tests, TLA+, Sigstore receipts, mutmut: only if a real false PASS shows the need.
- [x] **Audit limits A6, A8** ✅ 2026-11-30 (branch `audit-a6-a8-p32`): A6 a bore without `diameter` is
  checked at the width inferred from the hole wall at the seat; no closed wall there = `UNDECLARED` FAIL
  (`bore_reachability_wall_fail`). A8 the feature must be within `tol_mm` of the attachment point, not
  elsewhere on the part (`attachment_elsewhere_fail`). Mutants `bore_seat_not_inferred`,
  `bore_undeclared_passes`, `attachment_feature_elsewhere_ok` KILLED. Still open: hints are checked for
  presence, not wording (P39); an obstruction AT the seat shrinks the inferred width; a rotated plain slab
  reads as a feature.
- [ ] **OpenSCAD startup crash upstream report.** File one crash report with OpenSCAD / Qt
  (`localization_init` → `setlocale` racing Qt 6.8 `SandboxChecker` → `localeconv_l`). The shim
  stays until a fixed release.
- [ ] **GitHub Sponsors.** Maintainer signs up, then add `github: Altern92` to `.github/FUNDING.yml`.
- [x] **P30 rest: hosted web demo** ✅ 2026-11-30 (branch `p30-demo`): static page `docs/index.html` +
  assets in `docs/demo/assets/` (GIF story, real FAIL/PASS `validate_scad.sh --all` excerpts, three.js 0.160.0
  viewer of the gear pair STLs with a still-image fallback, `check_drawing.py` SVG of the spur). All assets come
  from `docs/demo/build_demo.sh` (plants the 38.5 mm bug in a temp copy, must FAIL; the committed example must
  PASS); `docs/demo/test_demo.sh` (CI lint job) checks references, sizes (2 MB/file, 5 MB total), README counts,
  pinned CDN, no leaked paths, with 4 negative cases. `docs/.nojekyll` so Jekyll does not touch the other docs.
  Still open: maintainer enables Pages (Settings → Pages → Deploy from a branch → `main` / `/docs`).
- [x] **Exit-code unification** (2026-11-30, branch `exit-codes`). Contract for every `check_*.py`,
  `acceptance.py`, `motion_sweep.py`: 0 pass, 2 not checked, 3 fail, 4 usage, 5 inconclusive; 1 = only
  an uncaught exception. Changed: FAIL 1 → 3 in `check_assumptions`, `check_connectivity`,
  `check_dimensions`, `check_features`, `check_plan`, `check_service_envelope`; bad input 2 → 4 in
  `check_fasteners` and `check_dependencies`; `verdict_cache.py` caches 0/3 (not 0/1). `validate_scad.sh`
  CHECK_RESULT lines unchanged (it read these checkers as 0 / non-0); a checker crash now prints `CRASH:`
  and ends the run `ERROR`, exit 6. Audit table + contract: `references/validation.md` "Exit codes".
  Guard: fixture `exit_code_contract` + 6 `exitcode_*` semantic mutants. No compatibility layer:
  user scripts testing `-eq 1` on those six checkers must test `-eq 3`.
- [ ] **P33 STEP export** → now part of the long-term goal, see P50 in §3.
- **P34 Not planned:** commercial-quality freeform surfaces. (Full FEA moved to §3 P51 on the
  maintainer's request 2026-11-29; still not a replacement for an engineer's analysis.)

## 3. Long-term goal: prototype large metal machinery (maintainer's request 2026-11-29)

Goal: the skill should take a researched, pre-calculated design (loads, ratios, materials,
sketches) to a prototype of a large machine with metal parts (machined, sheet metal, welded
frames), not only 3D-printed mechanisms. Order is by dependency: P50 and P56 first, everything else
builds on them. Each item still follows the feature-loop workflow, cites primary sources and has a
mutant that must FAIL. Boundary that stays: certified or safety-critical equipment (lifting,
pressure, guarding) still needs a responsible engineer and the applicable standards; the skill
prepares and checks, it does not sign off.

- [x] **P50 STEP / B-rep output (second kernel).** ✅ 2026-11-30 (branch `p50-step`, not pushed): a part may be
  `parts/<name>.py` (build123d, `result = <Part>`, declarations as `# EXPECTED_*` comments). `validate_scad.sh` builds it
  in the optional venv from `setup_env.sh --step` (build123d 0.13.0, Apache-2.0; 574 MB measured) in its own process
  (`step_part.py`) into `build/<name>.stl` (every mesh checker, unchanged) + `build/<name>.step`, not render-cached.
  `check_step.py` (gate `step`): the STEP re-imports with >= 1 solid and faces, B-rep volume = STL volume within
  area x 0.01 mm (the spike's 0-face STEP FAILs with a Hint). Placement stays in `layout.scad`; `assembly.scad`
  imports `build/<name>.stl`, so collisions etc. see both kernels; `check_joint_graph.py` counts `.py` parts. No venv:
  the part is SKIPPED by name, render/connectivity/step/collisions-pass INCONCLUSIVE, stale STL deleted. Fixtures
  `step_gates` (stub venv) and `step_parts` (real; venv subcases SKIP without it); 5 semantic mutants KILLED.
  **Limits:** `SENSITIVE_TO` not supported on `.py` parts (FAIL); bbox tolerance of a `.py` part still from OpenSCAD's
  default `$fa`/`$fs` (looser than the 0.01 mm deflection); `bore_candidates.py` and sub-features read `.scad` only.
  **Not planned:** OpenSCAD mesh -> STEP conversion (spike: an empty
  STEP, and a triangulated one would be useless to a CNC shop); STEP for organic parts; build123d twins of
  `patterns.scad` helpers unless a part needs one.
- [x] **P51 Linear static FEA.** ✅ 2026-11-30: `check_fea.py` (gate `fea`, `fea.json`), `fea_solve.py` + `fea_mesh.py` in the optional venv from `setup_env.sh --fea` (gmsh 4.15.2 GPL as a separate process only, scikit-fem 12.0.2, pyamg 5.4.1; ~200 MB). P2 tets, >= 3 mesh levels, peak von Mises (outside `singular_mm` of fixed/loaded regions) and max |u| must change < 5 % on both last pairs, else NOT CONVERGED (INCONCLUSIVE); DOF cap default 400000. Fixtures `fea_gates` (stub, no venv) and `fea_accuracy` (cantilever +0.33 % vs PL³/3EI, plate Kt +1.8 %, clamp edge NOT CONVERGED). **Limits:** linear elastic, small displacement, isotropic; no contact, buckling, plasticity, fatigue; mesh from the faceted STL; plane/box selectors only (no cylinder/bolt-hole selector); one part per case (no assemblies). Spike: `spike-p51/REPORT.md` (outside the repo).
- [x] **P52 Metal DFM.** ✅ 2026-11-29 (partial): `check_metal_dfm.py` (gate `dfm`, `dfm.json`): CNC inside corner radius vs tool radius (mesh sections + opening), pocket depth vs tool reach, hole depth/d (Hubs 4x); sheet min bend radius (required), hole-to-bend 4t and hole d >= t (Protolabs), K-factor flat length, DXF R12 flat pattern; fixture `metal_dfm`. ✅ 2026-11-30 (P52b): sheet minimum flange 4t and hole-to-edge 1.574 / 3.175 mm (Protolabs sheet guide), bend relief width >= t/2, depth >= t + r + 0.5 mm for a bend shorter than the blank (SendCutSend); CNC undercut = faces no declared `setups` direction sees (ray per face centre, stock-box faces exempt) + smallest setup count; `weld` torch access (33 rays along a declared torch cylinder, torch size / standoff required). **Open:** weld joint types (fillet size, groove prep: needs per-joint declarations and AWS D1.1 tables, not read), weld distortion, T-slot / lollipop side features, tool diameter and holder in the undercut check (one centre ray per face), corner relief where two flanges meet, relief slots in the DXF outline. **Was:** Rules per process with cited numbers: CNC (tool reach, inside-corner radius
  ≥ tool radius, hole depth/diameter), sheet metal (minimum bend radius, K-factor flat pattern,
  hole-to-bend distance), welding (access, joint types). DXF flat patterns for laser/waterjet.
- [x] **P53 Fatigue.** ✅ 2026-11-29: `check_metal_strength.py` `fatigue` (Marin, Kf from user Kt/q, Goodman/Gerber/ASME + yield; aluminium needs Sf at N cycles), fixture `metal_fatigue_bolt_weld`. Limit: infinite life for steel, Peterson charts read by the user. **Was:** Marin factors and Goodman/Gerber lines for steel and aluminium shafts and
  brackets (Shigley ch. 6); stress concentration factors from Peterson. Oracle: Shigley worked
  examples (numbers only, cited).
- [x] **P54 Bolted joints.** ✅ 2026-11-29: `bolted_joint` (At, kb, frustum km, C, Fi, n0/nL/np/nf Goodman), gate `metal`. Limit: one member material, bolt Se user-supplied (no Table 8-17 copy). **Was:** Preload, joint stiffness, separation and fatigue of bolts (VDI 2230 /
  Shigley ch. 8), on top of today's thread-engagement checks.
- [x] **P55 Welds.** ✅ 2026-11-29: `weld` (fillet 0.707 h / butt throat, line group primary + secondary + bending shear vs 0.30 FEXX or allow_mpa). Limit: no weld fatigue, HAZ, directional increase. **Was:** Fillet and butt weld throat stress under combined loads (Shigley ch. 9).
- [x] **P56 Metal standard-parts library.** ✅ 2026-11-29 (partial): `references/metal_parts.scad`, fixture
  `metal_parts_lib`. Done: ISO 4762/4032/7089 M3-M12, bearings 6000-6010/6200-6210, DIN 6885-1 keys/keyways
  d 6-85 (1968 table; 2021 edition not read), IPE 100-300, RHS with the EN 10219-2 corner band (ro passed by
  the caller). Open: aluminium extrusion profiles (no primary dimension table found), IPE 80 (not in the British Steel table) and 330+ (radii
  disagree between sources), an RHS size list, DIN 6885-1:2021 check. **Was:** ISO/DIN bolts, nuts, washers,
  bearings (6000/6200 series), shafts with keyways (DIN 6885), aluminium extrusion profiles, steel sections
  (IPE, RHS), with dimensions from the standards; unknown values assert, never default.
- [ ] **P57 Manufacturing drawings.** Partial ✅ 2026-11-30: `scripts/check_drawing.py` (on demand, not a
  validate gate), fixture `drawing_bom`, 7 semantic mutants. Done: DXF (R2000, mm) + SVG with front / top / side views
  from mesh silhouettes, ISO first angle (`--third-angle`), overall size + every `EXPECTED_HOLE` (Ø, centre from the
  bbox-min datum corner) dimensioned, title block (part, material, 1:1, mm, projection symbol, ISO 2768-m unless
  declared), ISO 1101 frames and datums only as declared in `drawing.json` (form / orientation / runout datum rules
  enforced); gate re-measures every stated number from the STL (stale / edited / hole-off-declaration drawing FAILs);
  `--bom` bom.csv (qty from LAYOUT + `instances` map, mass = volume x declared density, fasteners.json grouped).
  P57b ✅ 2026-11-30 (fixture `drawing_views`, 11 semantic mutants): hidden lines (sharp + contour edges, 0.5 mm
  pieces, covered by a nearer projected triangle = dashed; visible wins) and visible inner edges; one section A-A per
  part from `mesh.section` (even-odd loops, hatch, cutting line, wall runs on the mid-lines re-measured by the gate);
  leaders from each GD&T frame to its face / hole rim; layout: rows shortest-first, gaps sized to the rows, hole
  labels on the first spot free of other text (14-hole plate: 0 text overlaps, first and third angle); gate
  `drawing` in `validate_scad.sh --all` only with drawing.json (`--all`: re-check drawings on disk, make missing ones);
  projection symbol checked against ISO 128:1982 fig. 3 / 5 (iteh preview) and FIXED: the cone was drawn the wrong
  way round (small end must be left in both methods); ISO 5456-2 fig. 4 itself not seen (not in the free preview).
  P57c ✅ 2026-11-30 (fixture `drawing_tol_sections`, 8 semantic mutants): per-dimension tolerances in drawing.json
  `tolerances` (`[lower, upper]` or an ISO 286 class from `check_fits.py`), printed after the value and re-checked by
  the gate (missing / undeclared / changed = FAIL); P45 link: a `stackup.json` link `"drawing": "<part>.<key>"` must
  carry the drawing's deviations, else FAIL with Hint; several sections (`"sections"`, one letter each) with
  cutting-plane arrows in the viewing direction, each re-measured; `"hole_dims": "ordinate"` (shared coordinate rows,
  holes on one coordinate share a text). ISO 129-1 (tolerance order) and ISO 128-40/-44 (arrows) not seen.
  P57d ✅ 2026-11-30 (fixture `drawing_details` + `drawing_bom` extended, 16 semantic mutants): purchased parts in
  bom.csv (fasteners.json `purchased` bodies + drawing.json `purchased` with designation / qty / declared mass or
  blank, never density); declared feature dimensions (`features`: step / slot / boss, stated from the declaration,
  re-measured as the mesh surfaces nearest each end on a line along the axis; stale = FAIL); detail views (`details`:
  circle + letter, parent geometry enlarged, `DETAIL C (4:1)` label and repeated `C_<key>` dimensions both gated);
  datum feature triangles (filled, base on the feature, leader to the framed letter; ISO 5459 not read); `"standard":
  "ASME"` (third angle default, `DIMENSIONING ASME Y14.5-2018`, mm kept, ASME text not read).
  Open: edges behind the cut, automatic dimensions beyond bbox + holes + features + mid-line wall runs, jogged
  ordinate extension lines, the stack-up nominal (only the tolerance is linked), text-over-line clashes, hole Ø in
  detail views, ASME-specific symbols / decimal inch. **Was:** 2D views with dimensions and ISO 1101 GD&T (flatness,
  position, runout) generated from the model, plus a BOM; ties into the P45 tolerance stack-up.
- [x] **P58 Scale.** ✅ 2026-11-30 (closed with the verdict cache below). Partial ✅ 2026-11-29: bounding-box broad phase in `check_collisions.py` (fixture `scale_broadphase`,
  semantic mutants `collisions_no_broadphase` / `collisions_broadphase_no_margin`, generator `tests/tools/synth_assembly.py`;
  table in `references/validation.md` → Scale). Measured (median of 3, ~4k-12k faces/part): 20 / 50 / 200 parts
  2.87 / 14.1 / 312 s → 1.39 / 2.35 / 6.98 s; exact distance pairs 190 / 1225 / 19900 → 0 (95% of the old run was
  rebuilding both BVHs per pair). After it: `check_fits.py` 2.96 s, `check_assembly_sequence.py` 13.5 s at 200 parts;
  full `validate_scad.sh --all` is linear, ~1.7 s per one-cube part (30.8 / 48.0 / 98.8 s at 10 / 20 / 50), all
  OpenSCAD renders. Not done, by measurement: sub-assembly caching / per-sub-assembly validation -- the pairwise
  checks are no longer the bottleneck. Render cache ✅ 2026-11-30 (`scripts/render_key.py`, `scad_render` in
  `validate_scad.sh`, fixture `render_cache`, mutants `cache_key_ignores_includes` / `cache_key_ignores_args` /
  `cache_unresolved_include_cached`): key = sha256 of the .scad + include/use closure + openscad args incl. -D +
  OpenSCAD version, plus the STL's sha256, in `build/**/.cache/`; `SCAD_NO_CACHE=1` forces renders. Measured
  (`synth_assembly.py --scad`, one run each, shared machine): 50 parts main 91 s → warm 70 s (cold 103 s, one part
  edited 90 s); 200 parts 430 s → warm 249 s (cold 459 s, one edited 361 s). Limits: positioned renders all go
  through assembly.scad, whose closure is every part, so one edit re-renders every positioned part; no key (always
  rendered) for an unresolvable include or a file using import()/surface(); fonts for text() are not keyed; cold
  run pays ~0.1 s per render for the key. Next bottleneck, by profile of the warm 50-part run: the per-part
  checker processes (connectivity / dimensions / topology, ~0.5 s each) -- batch them in one process or cache
  their verdicts by the same key. Verdict cache ✅ 2026-11-30 (`scripts/verdict_cache.py`, `run_checker` in
  `validate_scad.sh`, fixture `verdict_cache`, mutants `verdict_stl_unkeyed` / `verdict_scad_unkeyed` /
  `verdict_code_unkeyed` / `verdict_args_unkeyed` / `verdict_env_unkeyed` / `verdict_no_cache_ignored`): connectivity /
  dimensions / features / topology replay their saved output + exit code when key = sha256 of STL bytes + .scad
  include/use closure + every scripts/*.py + checker args + interpreter/library versions is unchanged;
  `SCAD_NO_CACHE=1` reruns all. Chosen over a one-process batch mode: smaller change, warm check 0.33 s → ~0.05 s.
  Measured (bench per Python call profiled, one run each, shared machine): 50 parts cold/warm/one edited/no-cache
  83/50/67/75 s → 94/19/35/87 s; 200 parts warm 305 → 59 s, one edited 309 → 131 s, no-cache 341 → 308 s, cold 347 s
  (the 601 s "before" cold ran under other load). Verdict lines identical in every run. Limits: a miss costs ~0.05 s
  more per check (cold +~10 s at 50 parts); runs that wrote stderr or crashed are never stored; editing any
  scripts/*.py invalidates every verdict; sensitivity / proportions / silhouette / step are not cached (they
  re-render or read reference files); the one-part-edited run is now dominated by re-rendering every positioned
  part through assembly.scad (render-cache limit above) -- per-part positioned renders would be the next step if
  that ever matters.
  Also open: a dense assembly (many parts within 0.2 mm of each other's boxes) still builds one BVH per near pair;
  reuse one FCL object per mesh if that ever measures slow. **Was:** Assemblies with hundreds of parts: broad-phase
  collision culling, sub-assembly caching, per-sub-assembly validation, so a full machine validates in minutes, not
  hours. Measure today's time on a 50- and 200-part synthetic assembly first.
- [x] **P59 Dynamics.** ✅ 2026-11-30 (branch `p59-dynamics`, not pushed): `check_dynamics.py` (gate `dynamics`,
  `dynamics.json`, wired only when the file exists). `bodies`: mass, centre of mass, inertia tensor per part and assembly
  from the meshes (trimesh) + required density. `axes`: rotary J about the declared axis (parallel-axis theorem),
  T = (J_motor + J / (i^2 eta)) alpha i + (load + friction) / (i eta) vs the datasheet motor torque x safety; linear
  F = m a + load + friction; rotor inertia, gear efficiency (with a ratio) and motor values required, none invented.
  `modal`: f1 of K phi = w^2 M phi in the FEA venv (`fea_solve.py` modal branch, scikit-fem P2, eigsh shift-invert),
  same rule as `check_fea` (>= 3 levels, < 5 % on both last pairs, else NOT CONVERGED = INCONCLUSIVE), DOF cap 150000
  (LU 3.9 GB at 120k DOFs); FAIL below `min_freq_hz`; no venv = SKIP (INCONCLUSIVE next to other checks). Fixtures
  `dynamics_gates` (cylinder J -0.010 % vs 1/2 m r^2, offset -0.005 %, box +0.000 %; torque, gear, linear, usage,
  stub modal, validate wiring) and `dynamics_modal_accuracy` (cantilever f1 +0.06 % vs Euler-Bernoulli); 13 semantic
  mutants KILLED. **Limits:** rigid bodies, no damping, no transient / time history, no nonlinear (friction curves,
  backlash, large deflection); gravity torque declared, not computed from the centre of mass; no torque-speed curve,
  duty cycle / RMS torque, lead screw or belt conversion; modal on one part with fixed DOFs (no assembly, prestress or
  added mass); printed parts with infill are lighter than the solid mesh.

## 4. After the Codex audits (2026-12-01)

Sources: `bench/openscad-full-audit/OPENSCAD_AUDITAS.txt` (26 findings A01–A26), the reproducibility audit next to it,
and the maintainer's research plan PDF "OpenSCAD įgūdžių techninis tyrimas ir optimizavimo planas" (2026-12-01, audited
6fdc9e7, its N01–N08 are hypotheses: it ran no new CAD tests). Rule for every item here: reproduce it with a probe on
current main first; only a reproduced defect gets a fix, a fixture and a mutant. A10–A14 and A21 were reproduced on
5dd4642 (probes in `/private/tmp/claude-501/audit_probe/`) and are being fixed in branches `fix-a10-a14`,
`fix-a11-a12`, `fix-a13`, `fix-a21`.

- [x] **P60 Bore along its whole depth.** (PR #7) check_fits / check_features measure one section, so a blind or plugged hole
  passes (A23: 5 mm blind hole under 3 mm of material scored as a 5 mm bore). Sections at several depths plus a 3D
  gauge cylinder (minimum clear Ø, required depth) intersected with the part: blocked volume > tolerance = FAIL. Also
  eccentric bore and a thin web between two sections. Oversize still needs the section maximum.
- [x] **P61 Uncacheable inputs (N01, N02).** (PR #1) `rands()` without a seed and `text()` (system fonts) make the render key
  lie. render_key.py already refuses `import()`/`surface()`; add these two (bypass the cache, say why).
- [ ] **P62 Full containment (N07).** A body fully inside another has no intersecting faces; make sure collisions
  and motion checks catch it (volume test, not only surface contact). Fixture: small cube inside a big one.
- [x] **P63 Period shortcut tolerance (N06).** (PR #3) motion_sweep `symmetric_under()` uses 0.1 mm; a 0.03 mm functional gap
  can be violated by a bump below that. Tie the tolerance to the smallest declared gap, or sweep the full range. Probe from the second plan PDF: R10 rotor with one 0.06 mm bump, wall at 0.04 mm, min clearance 0.03,
  `teeth: 4` (short sweep) vs none (full sweep); short must not PASS while full FAILs. Short-term: `--full-sweep` whenever
  a declared clearance is below the symmetry tolerance.
- [ ] **P64 Mesh-resolution interval (plan §3.4).** -> Rust (scad-check). A reproduced false PASS at the tolerance boundary may qualify for a Python bug fix. When the facet error ΔD = D(1 − cos(π/n)) straddles a tolerance
  limit, report INCONCLUSIVE with the needed $fn instead of PASS/FAIL.
- [ ] **P65 One body registry (plan §3.1, A12, A15).** -> Rust (scad-check). A reproduced false PASS for a missing required body may qualify for a narrow Python fix. Collisions, behavior, motion and the validation record take
  one list of expected bodies with a role (fixed, moving, fastener, purchased, spare, reference); a missing required
  body blocks the assembly PASS; a `spare` part is checked as geometry but not as held. Fixes A15 (NO_JOINT spare
  passes joints, fails behavior). Same-bbox different-geometry identity via symmetric-difference volume (A12 rest). Spares as a structured `behavior.json`
  `"spares": [{"part", "reason"}]`, locked by check_limits like other exemptions; a spare inside the mechanism is still
  checked for contacts. Exports on cache miss go to a temp file first (validate_scad.sh scad_render).
- [ ] **P66 Validation record v2 (plan §4.5, A11 rest, A17).** -> Rust (scad-check). A reproduced false PASS from an empty signed source inventory may qualify for a Python fix within the current format. Part and assembly records separate; hashes via Python
  hashlib (Git Bash had no `shasum` and signed an empty `sources`); checker version in the record so a changed
  checker invalidates only its own results, not the render.
- [x] **P67 GenKit input contract (A01, A06, A07, A08).** (follow-ups -> Rust (scad-check)) (PR #8) Separate `genkit_input.json` from `design_manifest.json`
  (today GenKit --check passes a file check_intake rejects); lid lip deeper than the box cavity rejected before
  writing (814 mm³ overlap passed --check); relative include paths (absolute paths break a moved project); bad JSON
  (array, NaN, wrong kind) exits 4, not a traceback.
- [ ] **P68 Short path for one part (A02, plan §7).** -> Rust (scad-check). The Codex runs: with the skill median 37 commands / 17 min vs
  10 / 5.6 min without, same correctness. One validation command per run (validate --all and check_rules re-run the
  same gates); one part routes to openscad-cad's light path. Measure with the four-mode experiment (no skill,
  installed skill, full scad-modeler, short path) on the same model, fixed reasoning setting, rotated order.
- [x] **P69 Benchmark tasks (A22, A24, A26).** (PR #4) C3's R41 circle has two valid centres (628.18 g vs 783.78 g) and C4's
  pocket wall is our reading, not a drawing dimension: fix the prompts (state the branch) or score the branch
  choice separately; check the feature (slot centre, pocket depth, wall), not only mass. Bolt task t6: state the
  two-thread protrusion. `run-spec.json` per run (model, reasoning, CLI, skill commit, prompt hash).
- [ ] **P70 Windows / toolchain (A17–A20).** -> Rust (scad-check). One tool resolver (native OpenSCAD, bash, Python `Scripts/python.exe`),
  paths passed as arguments; doctor does a real export and checks DXF (ezdxf), STEP, FEA by running them; pinned
  OpenSCAD and Python lock files for reference runs, a separate latest-versions CI lane; a small Windows + Linux
  PR smoke set. Note: doctor.py checks the default venv, not `SCAD_VENV` (seen 2026-12-01).
- [x] **P71 Organic examples (A03).** (PR #9) limb() ignores d1; snap base has no snap geometry; ship runnable hull and BOSL2
  reference models (plan §9: O1/O2 with landmark, silhouette and thin-joint negatives).
- [x] **P72 Docs vs code (A04, A05).** (PR #6) templates/joints.json says a declared contact leaves the motion check,
  motion_sweep does the opposite; assembly template header path; confidence table vs physical calibration state.
- [x] **P73 Benchmark integrity rest (second plan PDF, PR 1).** (PR #2) score.py: catch render timeout / OSError per task, accept a
  UTF-8 BOM in answer.json, reject duplicate keys. Same fresh-export rule for `bench/agent_eval.py` render() and
  `bench/cswa-codex-repeats-2026-12-01/gear_pair.py` section() (fixed output paths today). Record skill commit and
  scorer commit separately; mark resumed `result.json` / `finished.json` rows as historical when the scorer changed.

## 5. New items for the external agent (2026-12-02)

Order, file ownership and acceptance per item: `bench/AGENT_WORK_QUEUE_2026-12-02.md`. A10–A14 and A21 are fixed on
main (edf7bec, 191/0); the follow-ups those fixes left are folded into P65 and P66 above.

- [x] **P74 Install from the git tree (A18).** (PR #11) install.sh copies the working dir: an untracked file ships with a commit
  label; needs rsync (missing in Git Bash). Package from tracked files only, reproducible file list and hashes.
- [x] **P75 Drawing open ends (P57 rest).** (PR #10) `hole_centre` parity negative case, hole Ø in detail views, edges behind cut.
- [ ] **P76 Approval status (A16).** -> Rust (scad-check). Checksum state and human-approval state shown apart; no human action = waiting.
- [x] **P77 Bench status accounting (A25).** (PR #5) Declared expected gate/status/exit per case; env exit 5 never "killed";
  unmutated control first; first try and recheck kept as separate rows.
- [ ] **P78 Seat obstruction, rotated slab (A6/A8 rest).** -> Rust (scad-check). A reproduced false PASS for an obstructed seat or a plain slab may qualify for a Python bug fix. Obstruction at the seat shrinks the inferred bore width;
  a rotated plain slab reads as a feature.
- [ ] **P79 Bevel undercut warning (P32 rest).** -> Rust (scad-check). z/cosγ < 2/sin²α.
- [ ] **P80 Vents under 3.5 mm (P38 rest).** A cavity vented only by a small hole passes today.
- [ ] **P81 Nut against the parts (P41 rest).** Nut inside material or without a seat.
- [ ] **P82 Examples vs the joint-overlap rule.** -> Rust (scad-check). Since A14 a solid pin needs `max_overlap_mm3` with a derivation;
  re-validate every example.
- [ ] **P83 Hint wording (P39).** Fixtures check hints for part name and numbers, not only presence.
- [ ] **P84 Safe render caching with BOSL2.** -> Rust (scad-check). Preserve cache invalidation for reachable external inputs.
