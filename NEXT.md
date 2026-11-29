<!-- RAG-passport: file=NEXT.md | skill=all | applies_to=[future-work, roadmap, known-gaps] | version=2026-11-27 | source=P29 + competitor comparison 2026-11-27 -->
# NEXT — work queue (as of 2026-11-27)

This file is the only list of known, unfinished work. The full history (P1–P29, the 2026-09
analysis, cost measurements) is archived in
[`docs/archive/NEXT_2026-11-27.md`](docs/archive/NEXT_2026-11-27.md); item IDs cited in code,
specs and `INCIDENTS.json` refer to that file.

**State:** 120 tests (119 fixtures + GenKit) green in dev and in the installed copy, 26
`check_*.py` checkers + motion sweep, a 26-rule gate, ~145 incident entries. Last done: P29
(gear axes and BOSL2 `gear_dist()` centre distance, commit a672032).

**Workflow for every code item:** `feature-loop` — Acceptance Criteria → maintainer approval →
TDD → fresh-context review → `scad-modeler/tests/run_all.sh` green in dev and via
`~/.claude/skills` → commit/push only with the maintainer's explicit yes → deploy with
`scripts/deploy_to_canon.sh`. Every new gate needs a negative case (a mutant that must FAIL).
When an item is done, mark it `[x]` with the commit hash.

---

## 1. Roadmap (positioning, decided 2026-11-27)

The niche is **"an AI agent that models multi-part assemblies and proves they work"**. Paid tools
(Zoo Text-to-CAD, Backflip, Autodesk Fusion AI) win on surface quality, STEP output and GUI; as
far as known (not verified against primary sources), none of them automatically checks
collisions, motion, gear meshing or part retention. Strengthen the niche; do not compete on
pretty surfaces.

**Open-source competitor (found 2026-11-27):** [earthtojake/text-to-cad](https://github.com/earthtojake/text-to-cad)
(MIT, ~27.6k stars, created 2026-04, build123d/OpenCASCADE, Claude Code plugin + 20 other agents,
GitHub Sponsors). Verified in its docs/code: exact B-rep interference at named poses with declared
`--fit` pairs; joint stops swept from geometry (`cad model ranges`); `gear_pair`/`screw_pair` as
kinematic couplings (ratio only); per-process DFM incl. FDM fits, clearances, trapped volumes;
CalculiX FEA; STEP, drawings, PCB, slicing. Not found in its docs (code not fully read, so
unverified): gear centre-distance geometry check, bolt reach / head clearance / covered host
holes, part-retention graph, mutation tests per checker, a stop gate that blocks the agent,
user-approved limit locks, sensitivity test. **Position this repo as the OpenSCAD option with
the strictest proof** (every gate has a mutant that must FAIL, nothing passes silently), not as
the only assembly checker. Research note: vault
`Research/Runs/2026/2026-11-27-openscad-skill-konkurentai-ir-tr-kstamos-patikros.md`.

Priority order: P30 → P38 → P35 → P31 → P32 → P36 → P37 → P39 → P40 → P41. P33 only on user demand. P34 is deliberately not planned.

- [x] **P30 Visible demo** ✅ 2026-11-27 wave 1: `examples/gear_reduction/make_demo.py` → `jam_vs_gear_dist.gif` (880×360, 30 frames) at the top of README. Remaining idea: hosted web demo. **Was: (highest impact, least code).** A short GIF or video at the top of
  `README.md`: prompt → model → checker FAIL → fix → OK (the gear-jam case from P29 is ready
  material). Optional later: a web page or hosted demo so people can see results without
  Claude Code. Goal: a visitor understands the value in 10 seconds (supports donations).
- [x] **P31 Wider strength checks (formulas, not FEA).** ✅ 2026-11-27 wave 2: `screw_pullout`
  (internal-thread stripping area), `press_fit` (Lamé hoop stress), transverse shear τ = 1.5 V/A on beams;
  fixture `strength_formulas`. Left: hollow shafts, creep/relaxation. **Was:** Extend `check_strength.py` beyond
  heat-set insert holes and simple beams: bending and shear of brackets, thread strip-out,
  wall thickness vs load, press-fit hoop stress. Each formula with a cited source and an
  analytic reference case. Engineers miss this most; it is cheap.
- [ ] **P32 More assembly checks (the unique advantage).** Wave 2 (2026-11-27) done: worm and bevel
  `gear_mesh` (`kind`), thread engagement + bottoming out, `mate()` (Pattern 6) + `check_fits.py`
  (hole = peg + clearance, ISO 286 H7/H8/H9/H11 with c11 d9 f7 g6 h6 k6 n6 p6 s6 u6). Left: bevel
  pitch-cone apex, spring length. Bearing seat depth ✅ 2026-11-28: fit `seat_depth_mm` in check_fits (bore run along
  the axis, fixture `fits_seat_depth`, mutant `fits_seat_unchecked`).
  Bevel apex tried 2026-11-28, not shipped: (1) static gap between the teeth fails because pairs are
  not phase-aligned (the p32 fixture pair interferes at every pose); (2) a linear fit of the tooth-tip envelope r_max(t)
  tracks an axial slide exactly (0.3 → 0.300 mm) but its absolute apex is biased (13.9 mm off for BOSL2 12T/20T m2),
  so a check needs a BOSL2 reference render with every declared gear parameter (face width, spiral, shift) — fragile.
  - Worm and bevel gears (today a `gear_mesh` on non-parallel axes says NOT CHECKED; RC
    `steering_reduction_gearbox` declares worm/bevel pairs as `gear_mesh`).
  - Bearing and shaft tolerances (fit classes, seat depth).
  - Spring and screw lengths (thread engagement, bottoming out).
  - **One interface, two parts ("stamping", idea from the Constructive library,
    codeberg.org/solidboredom/constructive; GPL-2.0 OR CERN-OHL-W, so reimplement the idea, never
    copy code).** A single interface module adds the peg/shaft to one part and cuts the hole
    with clearance from the mating part, so the two cannot drift apart. Work: (a) a `mate()`
    pattern in `openscad-cad/references/patterns.scad` that both parts `include`, with a
    `removing` flag for cutter-only shape (screw-head clearance, insertion path); (b) the
    clearance comes from one approved place (`tolerances.md` / `limits.lock`), not a literal in
    each part; (c) a check that, for each `joints.json` pair, hole Ø = peg Ø + declared
    clearance (FAIL otherwise; mutant: hole 0.3 mm too small). Targets the class-B incidents
    (holes that do not match their pegs).
- [x] **P35 Assembly sequence** ✅ 2026-11-27 wave 1: `check_assembly_sequence.py`, gate `assembly_sequence`, `assembly.json` exceptions + `press_fit`, fixture `assembly_sequence`. Limit: straight translation only. **Was: (can it be put together?).** Idea from SOMA's explode (each part's
  removal direction). For each part, search for a collision-free straight removal direction
  (axis-aligned first, then a sphere of directions) with the parts not yet removed; no order in
  which every part can leave = FAIL ("part X is trapped"). Declare exceptions (snap fits, flex,
  parts inserted before closing). Negative case: a pin inside a closed housing with no opening.
- [x] **P36 Untoleranced contact faces** ✅ 2026-11-27 wave 2 (`check_fits.py`, WARN; FAIL with `--strict`) (idea from PartCAD `pc qual test`). Two parts whose
  surfaces touch or nearly touch (< 0.3 mm) but are not declared as a fit / joint contact with a
  clearance = FAIL or WARN; ties into P32 `mate()`.
- [ ] **P37 Public benchmark run.** Own small bench done 2026-11-28: `bench/` (7 Bethune tasks, 21/22 values,
  6/7 tasks, 23 min, $10.50 API-equivalent on the subscription; t6 missed the 2P bolt margin). Public run still open.
  **Was:** Run the skill on MUSE (arXiv 2605.28579, assembly structure and
  interface clearances) or Parametric CAD Bench v3 (arXiv 2611.02659, open FreeCAD verifier;
  Claude Code + Opus 5.5 scored 61.03 % there) and publish the result in README. Needs the
  maintainer's approval if runs cost money. Gives P30 a number instead of a claim.
  Own small bench candidates with known answers (from 4 SolidWorks PDFs, 2026-11-27; full list and
  page numbers in the maintainer's notes, books are copyrighted so only dimensions are reused):
  Bethune 2016 metric gear projects (m1 N16/N48 on Ø12×80 shaft; m1.5 N18/N70 hubs Ø32/Ø40 bore 16,
  M3 set screws), the four-gear plate problem (m2.5 N20/N50), M10×1.25 tapped joint, floating/fixed
  fastener plates, U-bracket with sleeve bearings (H9/d9 shaft, H7/p6 housing); SOLIDWORKS
  *Introduction* box + lid with 5 mm lip; Student Guide Tutor1/Tutor2 (parametric edit) and the
  CSWA tool block (mass answers given).
- [x] **P38 Port FDM printability** ✅ 2026-11-27 wave 2 (knife edges WARN, stair stepping and support volume INFO; still not ported: thick sections, horizontal round holes, trapped volumes, in-place print clearances) (first batch ✅ 2026-11-27 wave 1: build volume, overhang regions, bridge span, bed-contact warning; left: knife edges, stair stepping, support volume) **Was: rules from text-to-cad** (MIT, same library: trimesh).
  Source: `earthtojake/text-to-cad` `packages/cad/src/cad/trimesh/_printing.py` (1714 lines) and
  `packages/cad/src/cad/_internal/dfm/printing.py` (rules with numbers and cited sources, e.g. FDM
  wall 0.8 mm = two 0.4 mm beads, Hubs; in-place print fits fuse under 0.76 mm, Xometry). Ours
  (`check_printability.py`) covers only overhangs and thin walls. Candidates: bridges, knife
  edges, stair stepping, bed contact / warping, support volume, thick sections, unsupported
  horizontal round holes, trapped volumes, build volume, clearances between parts printed
  together. Port one rule at a time, each with its own fixture and mutant; keep the MIT notice
  (copyright + licence text) at the top of every file that contains copied code; recheck every
  number against its primary source. First check how much of it depends on their `meshops`
  module (unverified; may enlarge the job).
- [x] **P39 "Hint:" in every FAIL message.** ✅ 2026-11-28: ~140 hints over 28 checkers; fixture `fail_hints`
  (shim audit, 361 FAIL blocks, ~5.5 min) + mutant `hint_fits_peg`. Limit: static fixture list; hints checked for presence, not wording. Each checker FAIL says what to change, e.g. "move or
  resize one of the two, or declare the pair in joints.json with an interference window" (pattern
  from text-to-cad: "a fit is named, never inferred"). Fixture: grep that every FAIL line from the
  mutant suite carries a Hint.
- [x] **P40 Positional tolerance of fastener holes** ✅ 2026-11-28: `position_tol` in fasteners.json, fixture
  `fasteners_position_tol` (book oracle), 3 mutants. (Bethune, *Engineering Design and Graphics
  with SolidWorks 2016*, §8-43 floating / §8-46 fixed fasteners). Floating fastener (bolt + nut,
  clearance holes in both parts): hole Ø − positional tolerance T ≥ fastener Ø (H − T = F). Fixed
  fastener (screw into a tapped/insert hole): H − 2T = F. Check: for each declared screw pattern,
  FAIL when clearance hole Ø − fastener Ø is smaller than the declared/printer positional tolerance
  (one T for floating, 2T for fixed). Book's worked numbers make the fixture oracle (Ø20 holes on
  50 mm centres, T 0.03 → floating 19.97, fixed 19.94).
- [x] **P41 Tapped/pilot hole depth and bolt length (2P rules)** ✅ 2026-11-28 (tapped-hole part): WARN below 2P past
  the tip, fixture `fasteners_2p` (M10×1.25 oracle), 2 mutants. Bolt protrusion past a nut is left: fasteners.json
  has no nut position. (Bethune §6-11, §6-13): a tapped
  blind hole runs ≥ 2 pitches past the screw tip; a bolt sticks out ≥ 2 pitches past its nut.
  Extends wave 2's bottoming-out FAIL (today 0.3 mm margin) with the 2P margin as WARN; oracle from
  the book's M10×1.25 example (10 mm plate → hole 18 deep).
- [x] **P42 Volume / mass gate (CSWA-style)** ✅ 2026-11-29: `// EXPECTED_VOLUME: <formula>` and
  `// EXPECTED_MASS: <g> @ <g/cm3>` in `check_dimensions.py` (`volume_formula.py`); circle/cyl/cone/sphere give
  OpenSCAD's exact facet volume (equal to the mesh to 1e-16), PI needs a locked `EXPECTED_VOLUME_TOL`.
  Fixture `dimensions_volume` (14 cases incl. code injection), 6 mutants, `limits_lock` 2 cases.
  Next idea: CSWA sample parts as a drawing → model → mass benchmark (answers are published; needs P37-style permission).
- [ ] **P33 STEP export (later, only if users ask).** Would need a second CAD kernel (CadQuery /
  build123d) beside OpenSCAD: large job and long-term maintenance. Today output is STL/DXF.
- **P34 Not planned:** organic/freeform surfaces at commercial quality and full FEA. Funded
  commercial tools own this; OpenSCAD (CSG + meshes) is the wrong base for it.

## 2. Open items carried over from the archive

- [x] **Example `limits.lock` (R-26).** ✅ 2026-11-27: 12 limits approved with the maintainer's quote
  (`examples/gear_reduction/limits.lock`).
- [ ] **P24 rest (kinematics/strength).** `front_axle_v4` joint `type`/`dof`/`angle` (likely
  FAIL: upper ball 22.8°); 3 g landing `loads.json` on the arms.
  Spec: `docs/superpowers/specs/2026-11-18-p24-kinematics-strength-ac.md`.
- [ ] **P28 candidates.**
  - ~~multi-shell body accepted as one~~ ✅ 2026-11-27: not reproducible on current code
    (`loose_pieces` FAILs a ball pulled 5 mm away); fixture `behavior_multishell` keeps it so.
  - ~~angle `echo` only from the top-level scad~~ ✅ 2026-11-27: joint bodies' own `scad` read too.
  - ~~`bounded_depth`: a thin plate deep inside a block is measured by its thickness~~ ✅ 2026-11-27
    wave 2 (contained part → distance to move it out; fixture `collisions_sunk_plate`).
  - ~~`bounded_depth` overestimates shallow tilted contacts~~ ✅ 2026-11-28: `piece_depth` (rays along big-face
    normals) reads 0.1 → 0.100, 0.5 → 0.500; fixture asserts exact values, mutant `collisions_obb_depth_only`. Was: in `collisions_tilted_contact` a 0.1 mm sink
    reads 1.5 mm (smallest extent of the contact ring's box, pre-existing). The fixture only asserts
    ≥ 0.4, so it cannot catch it; a tolerated small interference may FAIL its window. Needs a
    tighter depth (e.g. along the contact normal) and an exact-value fixture.
  - ~~`$fn/$fa/$fs` into `limits.lock`~~ ✅ 2026-11-28: top-level values locked (smaller $fn / larger $fa, $fs =
    loosened; a new one is compared with OpenSCAD's defaults 0/12/2). Hook installation ✅ 2026-11-28:
    `install.sh --register-hook` (once, backup, refuses broken JSON; `test_install` 7/7). HMAC receipts ✅ 2026-11-29: `validate_scad.sh` signs the receipt
    (`receipt_sign.py`, per-machine key); the stop gate blocks an unsigned or changed receipt and a session that reads
    the key or runs the signer (fixture `stop_gate`, mutant `receipt_verify_always_true`). Limit: same-user key file.
  - ~~Second external audit~~ ✅ 2026-11-28 (fresh agent, every case reproduced): 10 false PASS, 0 false FAIL.
    All 10 fixed 2026-11-28, each with a red fixture first and a semantic mutant (KILLED):
    A1 `motion_sweep` tooth-zone face overlap (`example_gear_reduction`); A2 layer support propagation
    (`printability_layer_support`); A3 idle per body (`kinematics_gates`); A4 any body below ground
    (`behavior_gates`); A5 roundness <= hexagon (`features_slot_fail`); A6 ray-cast path + optional `diameter`
    ring (`bore_reachability_skin_fail`); A7 every depth + 360-ray wall (`strength_gates`); A8 bare block +
    exact part name (`attachment_bare_fail`); A9 exact sub-feature names, A10 empty solo render = FAIL
    (`subfeature_names_exact`). A2 cantilever limit fixed 2026-11-28 (a bridge must be carried on two opposite
    sides; 2.4 mm cantilever on 60° ridges now FAILs, mutant `printability_cantilever_as_bridge`). Limits: A6 without `diameter`
    is centreline only (NOTE printed); A8 a part with a feature elsewhere but not at the point still passes.
    Original findings:
    - A1 gear pair stacked axially (0 face overlap) passes `--all`: centre distance ignores axial position.
    - A2 printability: egg-crate underside hides a 40x40 cantilever; "carried" accepts a wall hanging in air.
    - A3 `dof.idle` only adds to the count (absorbs any loose DOF, even on a static body).
    - A4 STANDS: a non-ground body through the floor passes.
    - A5 check_features: 8x30 slot passes as a Ø8 hole (only min radius compared).
    - A6 bore reachability: centreline only (Ø1 pinhole and 0.2 mm skin pass).
    - A7 check_strength insert: median of 5 depths hides a bad top; 12-ray ring misses a slit.
    - A8 check_attachment: bare plate passes (no feature check); part matched as substring.
    - A9 subfeature exemptions match substrings incl. the part prefix.
    - A10 validate_scad.sh: a SUBFEATURE that renders nothing is only a warning.
    Low: joint_graph `--geometry` bridges via an undeclared body (full pipeline still fails).
  - ~~Mutant-coverage gate per checker~~ ✅ 2026-11-28: `mutant_coverage` also requires a semantic row per checker
    (29/29, 20 new rows, all KILLED). Left: more metamorphic and analytic reference cases.
  - ~~Purchased-parts library~~ ✅ 2026-11-28: `references/purchased_parts.scad` (MG996R 40.7×19.7×42.9,
    INJORA 80 mm shock 80/62/18, RC4WD Z-S0398); unpublished dims (◇) have no default and assert; envelopes
    circumscribed (the fixture caught inscribed cylinders 5 % small). Fixture `purchased_parts_lib`.
    Real-part measurements (servo tabs, shock OD, Z-S0398 swing) are the maintainer's own work, not tracked here.
  - ~~Joint angle from geometry, not from `echo`~~ ✅ 2026-11-28: Kabsch rotation per body from the dof pose
    (revolute turn, or `angle.axis` tilt); lower bound FAILs an echo that understates the turn; echo optional
    for revolute / axis. Fixture `kinematics_gates` (6 new cases), 4 mutants.
  - ~~Joint real stops~~ ✅ 2026-11-28: `motion_sweep.py` `"stops"` sweeps past each named end of `range_deg`
    and FAILs when the parts do not meet within `within_deg`; prints the real stop. Fixture `motion_stops`,
    2 mutants. Also removed a doubled Hint line. `check_behavior.py` stops ✅ 2026-11-28: `"stops": [{"pose": ..}]`
    must bring two non-joint bodies within 0.05 mm (fixture `behavior_gates`, mutant `behavior_stop_any_distance`).
- [ ] **P25 rest (protected laws).** `limits.lock` for the RC projects (needs the maintainer's
  quote); property-based tests (Hypothesis / CrossHair), TLA+ model, Sigstore receipts, mutmut
  trial — all optional, try only if a real false PASS shows the need.
- [x] **P20b limit.** ✅ 2026-11-27 wave 2: every contact plane is checked (`fasteners_mount_two_plane_fail`). **Was:** The host-hole inventory checks only one (the largest) contact plane of a
  mounted part; a part touching the host on two planes can still hide a covered hole.
- [x] **PETG tolerances** ✅ 2026-11-28: not a one-off table — the maintainer prints and measures the coupon
  before EACH print. `printer_profile.json` (material, measured date, holes) counts only on that day
  (`doctor.py` `calibration_status` ok/stale/invalid/none; fixture `doctor_calibration_fresh`, mutant
  `doctor_profile_never_stale`). R-14, both SKILL.md and tolerances.md say so. Never invent numbers.
- [x] **Plugin icon** ✅ 2026-11-27: `.claude-plugin/icon.png` (1024 px, regenerate with
  `.claude-plugin/make_icon.py`). Only needed when submitting to the official plugin catalogue.
- [x] **Donation button** ✅ 2026-11-27: Ko-fi (`.github/FUNDING.yml` `ko_fi: altern92`, README § Support).
  Left: GitHub Sponsors (maintainer signs up; then add `github: Altern92` to FUNDING.yml).
- [x] **Flaky full-suite runs (seen 2026-11-28/29)** ✅ 2026-11-29 (likely cause, shim in place; watch the next runs). Three of four full runs failed once each, each in a different place:
  `pipeline_catches_three_defects` under the fail_hints shims; `metamorphic_checks`, where the insert worst-depth was a tie, now
  rounded in `check_strength.py`; and a `collisions_sunk_plate` baseline, where the depth was 10.500 in 12 of 12 repeats. None reproduces alone. The semantic runner now
  prints the tail of a red baseline; read it the next time one appears. 2026-11-29: not load: the three fixtures ran 12 times each, two copies at once (6-way parallel), 36/36 green; each fixture works in its own mktemp dir, run_all is sequential. **Likely root cause found 2026-11-29:** OpenSCAD 2026.10.11 itself segfaults at startup now and then (6 crash reports in ~/Library/Logs/DiagnosticReports, 2026-11-28 18:33 to 11-29 08:16, all during suite runs, all one signature: main thread `localization_init` -> `setlocale` while Qt 6.8's `SandboxChecker` thread runs `SecStaticCodeCheckValidity` -> `snprintf` -> `localeconv_l` reads a NULL locale, EXC_BAD_ACCESS at 0x48, ~0.1 s after launch). A crashed render = a red fixture that never reproduces. Fix: `scripts/bin/openscad` reruns a run that died of a signal within 1 s (3 runs at most); validate_scad.sh and tests/run_all.sh put it first in PATH (fixture `openscad_shim`, incl. a crash-once validate run). Left: report upstream (OpenSCAD / Qt) with one crash report.
- [ ] **Exit-code unification** — deliberately not done: `validate_scad.sh` and fixtures rely on
  the current codes (6 checkers return 1, 6 return 3). Only together with a `check_*.py` v2 and
  a compatibility layer.
- [x] **Cost re-measurement** ✅ 2026-11-28 with the bench (`bench/README.md`, skills 4271c78, Opus 5.5): $0.56-$2.19
  API-equivalent per task (openscad-cad single part $0.56-0.71, scad-modeler assembly $1.12-2.19), 0.9-7.6 min, 8-76 turns;
  output 4-31 k tokens, cache reads 0.4-3.5 M. Was: agent cost was not re-measured after the context-leak fix and
  P18/P19 slimming; measure together with coverage, not alone (needs approval if it uses paid
  runs).
