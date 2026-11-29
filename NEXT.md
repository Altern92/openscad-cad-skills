<!-- RAG-passport: file=NEXT.md | skill=all | applies_to=[future-work, roadmap, known-gaps] | version=2026-11-29 | source=cleanup 2026-11-29 + Gemini/agent-reach research 2026-11-29 -->
# NEXT — work queue (as of 2026-11-29)

This file lists only open work. Done items and their history are archived:
[`docs/archive/NEXT_2026-11-29.md`](docs/archive/NEXT_2026-11-29.md) (P30–P42, audit A1–A10, flaky-suite
root cause) and [`docs/archive/NEXT_2026-11-27.md`](docs/archive/NEXT_2026-11-27.md) (P1–P29). Item IDs
cited in code, specs and `INCIDENTS.json` refer to those files.

**State:** installed copy at 582d7d8 (volume/mass gate, OpenSCAD startup-crash shim), canonical suite
157/157, CI green. Shaft and spring load cases (`check_strength.py`, fixture `strength_shaft_spring`,
5 mutants) are written but not committed yet.

**Workflow for every code item:** `feature-loop`: Acceptance Criteria → maintainer approval → TDD →
fresh-context review → `scad-modeler/tests/run_all.sh` green in dev and via `~/.claude/skills` →
commit/push only with the maintainer's explicit yes → deploy with `scripts/deploy_to_canon.sh`. Every
new gate needs a negative case (a mutant that must FAIL). Every formula cites its primary source and has
an analytic reference case computed by us, never copied from an AI tool. When an item is done, mark it
`[x]` with the commit hash.

**Positioning (unchanged since 2026-11-27):** the OpenSCAD option with the strictest proof for
multi-part assemblies (every gate has a mutant that must FAIL). The main open-source competitor,
earthtojake/text-to-cad, has STEP, CalculiX FEA and OrcaSlicer slicing; do not compete on those.

Priority order: P43 → P44 → P45 → P47 → P46 → P48 → P37 → P49, then the long-term metal-machinery
track in §3 (P50 → P56 → P51 → P52 → P53 → P54 → P55 → P57 → P58 → P59). The rest only when needed.

---

## 1. New items (from the 2026-11-29 research)

Source: vault `Research/Runs/2026/2026-11-29-scad-modeler-tolimesnio-tobulinimo-galimyb-s.md`
(Gemini "Deeper analysis" plus agent-reach arXiv/GitHub search; numbers rechecked by hand).

- [ ] **P43 Snap-fit cantilever.** `loads.json` `"snap"`: length L, root thickness h, width b,
  undercut y, lead-in angle α, friction μ, material. Strain ε = 3yh/(2L²) (constant section) ≤
  allowable strain (datasheet → FAIL, absent → WARN); deflection force F = bh³Ey/(4L³); mating force
  F·(μ + tanα)/(1 − μ·tanα). Allowable strain drops when the beam bends across layers (reuse the
  layer-direction rule in `check_strength.py`). Source: Bayer/Covestro "Snap-Fit Joints for Plastics"
  (open the PDF and cite the page). Oracle (our numbers): y 1.2, h 1.5 → L 15 gives ε 0.012, L 8
  gives ε 0.042.
- [ ] **P44 Column buckling (Euler/Johnson).** `loads.json` `"column"`: axial force, length, end
  condition K (2 free-fixed, 1 pinned, 0.5 fixed-fixed); I_min and A from the mesh section along the
  load axis. Euler P = π²EI/(KL)² when slenderness KL/r ≥ √(2π²E/σy), else Johnson
  A(σy − σy²(KL/r)²/(4π²E)). Source: Shigley ch. 4. Oracle (our numbers): 4×4 mm PLA, L 120, E
  3500 MPa, K 1 → 51.2 N (K 0.5 → 204.7 N). Gemini's 140 N for this case was wrong; do not reuse it.
  Limit: infill lowers real I; state the solid-section assumption.
- [ ] **P45 1D tolerance stack-up.** Along a declared chain (e.g. housing − bearing − spacer −
  bearing − circlip), add nominal sizes and tolerances: worst case G − Σtᵢ and RSS G − √Σtᵢ². FAIL
  when worst case < 0 on a sliding fit (WARN when only RSS ≥ 0). Tolerances from ISO 286
  (`check_fits.py`) plus the measured printer tolerance from `printer_profile.json` (never an invented
  FDM default). Oracle: gap 0.30, four parts ±0.15 → worst −0.30, RSS 0.00. Source: ASME Y14.5 /
  Drake, *Dimensioning and Tolerancing Handbook* (cite the page).
- [ ] **P46 Operating temperature vs HDT.** `behavior.json` or `loads.json` `env_temp_c`; FAIL
  when T_env > HDT(0.45 MPa) − margin for the part's material. Needs HDT per material in
  `materials.json` from datasheets (ASTM D648 / ISO 75); materials without a datasheet HDT → NOT
  CHECKED, not a guess. Oracle: PLA at 50 °C next to a motor FAILs, PETG/ASA pass (with their
  datasheet values).
- [ ] **P47 Horizontal round holes (teardrop).** Takes over the P38 leftover rule. A hole whose axis
  lies in the bed plane needs a roof at ≤ 45° (teardrop or diamond) or a span the printer can bridge;
  otherwise the top sags and the shaft or bearing does not fit. Oracle: Ø4/Ø8/Ø12 round bores vs
  the same with a 45° teardrop roof. Check the bridge-span number against a primary source before
  using it (Gemini's 6–8 mm is unverified). Exception: a one-layer sacrificial membrane.
- [ ] **P48 Slicer as a second oracle.** Run PrusaSlicer or OrcaSlicer CLI (if installed; doctor
  reports it) on each part in its print orientation and compare its support volume, warnings and
  thin-wall messages with `check_printability.py`. Disagreements become fixtures. Optional gate:
  never required for validate to pass on a machine without a slicer. Check the CLI flags in each
  slicer's docs first.
- [ ] **P49 Design-intent check (research).** Idea from CIT-CAD (arXiv 2609.07434): extract the
  constraints actually present in the program (holes, counts, symmetry, Booleans) and compare them
  with the declared intent, beyond the `EXPECTED_*` dimensions we have. First step: read the paper
  and list which of its constraint types we cannot check yet. Related: Pointer-CAD v2 (arXiv
  2606.29301) on dimension-level accuracy.

Considered, not planned: a bed-adhesion peel / tipping model (no primary-source formula found,
Gemini's model was ad hoc).

## 2. Carried over (still open)

- [ ] **P37 Public benchmark run.** Own bench done (`bench/`, 6/7 tasks). Public run on MUSE (arXiv
  2605.28579) or Parametric CAD Bench v3 (arXiv 2611.02659) still open; needs the maintainer's
  approval if runs cost money. Also: CSWA sample parts as a drawing → model → mass benchmark
  (answers are published; uses the P42 volume/mass gate).
- [ ] **P32 rest: bevel pitch-cone apex.** Tried 2026-11-28, not shipped (teeth not phase-aligned;
  tip-envelope fit biased 13.9 mm). Needs a BOSL2 reference render with every declared gear
  parameter. Formula for when it is retried: tanγ₁ = sinΣ/(cosΣ + z₂/z₁); undercut when
  z/cosγ < 2/sin²α (17.1 at 20°).
- [ ] **P38 rest.** Thick sections, trapped volumes, clearances between parts printed together
  (in-place print). Horizontal round holes moved to P47.
- [ ] **P41 rest.** Bolt protrusion ≥ 2P past its nut; `fasteners.json` has no nut position yet.
- [ ] **P31 rest: creep / relaxation.** Needs per-material creep data; `materials.json` has none.
- [ ] **P24 rest (kinematics/strength).** `front_axle_v4` joint `type`/`dof`/`angle` (likely FAIL:
  upper ball 22.8°); 3 g landing `loads.json` on the arms. Spec:
  `docs/superpowers/specs/2026-11-18-p24-kinematics-strength-ac.md`. Needs the maintainer's RC data.
- [ ] **P25 rest (protected laws).** `limits.lock` for the RC projects (needs the maintainer's quote);
  property-based tests, TLA+, Sigstore receipts, mutmut: only if a real false PASS shows the need.
- [ ] **Audit limits.** A6 bore reachability without `diameter` is centreline only (NOTE printed);
  A8 a part with a feature elsewhere but not at the attachment point still passes. Hints are checked
  for presence, not wording (P39).
- [ ] **OpenSCAD startup crash upstream report.** File one crash report with OpenSCAD / Qt
  (`localization_init` → `setlocale` racing Qt 6.8 `SandboxChecker` → `localeconv_l`). The shim
  stays until a fixed release.
- [ ] **GitHub Sponsors.** Maintainer signs up, then add `github: Altern92` to `.github/FUNDING.yml`.
- [ ] **P30 rest.** Hosted web demo (optional).
- [ ] **Exit-code unification.** Deliberately not done: `validate_scad.sh` and fixtures rely on the
  current codes. Only together with a `check_*.py` v2 and a compatibility layer.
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

- [ ] **P50 STEP / B-rep output (second kernel).** CadQuery or build123d (OpenCASCADE) beside
  OpenSCAD, so parts leave as STEP for CNC shops and other CAD. First a spike: can the existing
  checkers run unchanged on the B-rep's tessellation, and how much of `patterns.scad` must be
  ported. Check both libraries' licences and maintenance in their registries before choosing.
- [ ] **P51 Linear static FEA.** CalculiX (or another open solver) for parts the closed-form
  formulas cannot cover: peak stress, safety factor, deflection. Oracle: textbook cases where the
  closed form is known (cantilever, plate with a hole: Kt from Peterson), mesh-convergence check
  required before a result counts.
- [ ] **P52 Metal DFM.** Rules per process with cited numbers: CNC (tool reach, inside-corner radius
  ≥ tool radius, hole depth/diameter), sheet metal (minimum bend radius, K-factor flat pattern,
  hole-to-bend distance), welding (access, joint types). DXF flat patterns for laser/waterjet.
- [ ] **P53 Fatigue.** Marin factors and Goodman/Gerber lines for steel and aluminium shafts and
  brackets (Shigley ch. 6); stress concentration factors from Peterson. Oracle: Shigley worked
  examples (numbers only, cited).
- [ ] **P54 Bolted joints.** Preload, joint stiffness, separation and fatigue of bolts (VDI 2230 /
  Shigley ch. 8), on top of today's thread-engagement checks.
- [ ] **P55 Welds.** Fillet and butt weld throat stress under combined loads (Shigley ch. 9).
- [ ] **P56 Metal standard-parts library.** ISO/DIN bolts, nuts, washers, bearings (6000/6200
  series), shafts with keyways (DIN 6885), aluminium extrusion profiles, steel sections (IPE, RHS),
  with dimensions from the standards; unknown values assert, never default.
- [ ] **P57 Manufacturing drawings.** 2D views with dimensions and ISO 1101 GD&T (flatness,
  position, runout) generated from the model, plus a BOM; ties into the P45 tolerance stack-up.
- [ ] **P58 Scale.** Assemblies with hundreds of parts: broad-phase collision culling, sub-assembly
  caching, per-sub-assembly validation, so a full machine validates in minutes, not hours. Measure
  today's time on a 50- and 200-part synthetic assembly first.
- [ ] **P59 Dynamics (later).** Inertia, motor/actuator sizing (torque, acceleration), first
  natural frequency of frames; only after P51.
