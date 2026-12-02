# Work queue for the external agent (2026-12-02)

The agent works on its own PC and shares only through GitHub. Repo: `Altern92/openscad-cad-skills`.
Item details (why, source finding) are in `NEXT.md` §4 and §5; this file says what to do, in which order,
and what "done" means.

## Rules (all items)

1. Start every item from the newest `origin/main`: `git fetch && git switch -c agent/pNN-<short> origin/main`.
2. **Never push to `main`.** Push the branch and open a PR (`gh pr create --base main`). If PRs are not possible,
   push the branch only; the maintainer merges.
3. **Reproduce first.** Write a probe on current main that shows the defect (wrong PASS, crash, wrong exit code).
   If it does not reproduce, open no fix: push a branch with the probe and a note "not reproduced" and move on.
4. Every fix: a fixture under `scad-modeler/tests/fixtures/<name>/run_test.sh` that FAILS on the old code and passes
   on the new, plus at least one line in `scad-modeler/tests/semantic_mutants.tsv`
   (`id<TAB>checker<TAB>find<TAB>replace<TAB>fixture`, find must occur exactly once) that the fixture KILLS.
   Exit-code contract: 0 PASS, 2 not checked, 3 FAIL, 4 usage, 5 inconclusive, 1 = crash only.
5. Run only the fixtures you touched, and your mutants (from `scad-modeler/`, header line + your rows only):
   `(head -1 tests/semantic_mutants.tsv; grep -E '^(id1|id2)\b' tests/semantic_mutants.tsv) > /tmp/mine.tsv`
   then `python tests/tools/semantic_mutants.py "$PWD/scripts" "$PWD/tests/fixtures" /tmp/mine.tsv` (exit 0 = all
   KILLED; paths must be absolute, relative ones give BASELINE_RED). Fixtures run with
   `SCAD_MODELER_SCRIPTS="$PWD/scripts" bash tests/fixtures/<name>/run_test.sh`. The maintainer runs the full 191-test suite after merge. Do not edit unrelated fixtures
   to make them pass; if one breaks, say so in the PR.
6. Do not touch: the RC projects (P24, P25), `bench/results-*` branches, `limits.lock` values, `INCIDENTS.json`.
   Windows-only workarounds go into the PR text, not into code, except in P70.
7. A formula needs a primary source in a code comment and a hand-computed reference case in the fixture.
8. PR text (short): what changed, the probe output before and after, which fixture/mutants, what you ran, what you
   did NOT run. Update the item in `NEXT.md` to `[x]` with the PR number.
9. Keep files owned by one item per wave (table below). Two open PRs must not edit the same file, except
   `semantic_mutants.tsv` and `NEXT.md` (append-only; on conflict keep both sides).

## Wave 0: measurements (already specified)

`bench/AGENT_TEST_PLAN_2026-12-02.md` T1–T4 on branch `results-2026-12-02`. Do this first if not done; it shows
whether the six P0 fixes work on Windows.

## Wave 1: in parallel (disjoint files)

| Item | Files it owns | Done when |
|---|---|---|
| **P73** scorer integrity | `bench/score.py`, `bench/test_score.sh`, `bench/agent_eval.py`, `bench/cswa-codex-repeats-2026-12-01/gear_pair.py` | render timeout / OSError per task = that task 0 points with reason, run continues; UTF-8 BOM answer.json accepted; duplicate JSON keys rejected; agent_eval and gear_pair export to a fresh temp file (old file never scored); test_score.sh has a case per rule |
| **P69** task prompts + run-spec | `bench/tasks.json`, `bench/run_bench.sh`, `bench/README.md` | C4 prompt states the pocket wall as a drawing dimension or the scorer scores it separately; t6 states the two-thread protrusion; every run writes `run-spec.json` (model, reasoning, CLI version, skill commit, scorer commit, prompt sha256) |
| **P77** bench status accounting (A25) | `bench/pipeline_bench.py`, `scad-modeler/tests/genkit/geom_mutation.py` | each case declares expected gate + status + exit code; a missing module / env exit 5 never counts as "killed"; mutations run only after an unmutated control passes; first and recheck rows kept separate |
| **P61** uncacheable inputs | `scad-modeler/scripts/render_key.py` (+ its fixture) | `rands()` without seed and `text()` make the key "uncacheable" with the reason printed; check_behavior then renders into its per-run temp dir (already exists for import/surface) |
| **P60** bore along depth | `check_fits.py`, `check_features.py`, `check_bore_reachability.py` | blind hole (5 mm hole, 3 mm material left in it) FAILs where it passed; plugged hole at mid depth FAILs; eccentric bore FAILs; a clean through hole still PASSes |
| **P63** period-shortcut tolerance | `motion_sweep.py` | probe from NEXT P63 (R10 rotor, 0.06 mm bump, wall at 0.04, min clearance 0.03, `teeth: 4`): short sweep must not PASS where full sweep FAILs |
| **P67** GenKit input contract (+A09) | `scad-modeler/gen/*`, `scad-modeler/kit/*`, `scad-modeler/tests/genkit/*` (not geom_mutation.py) | separate `genkit_input.json`; lid lip deeper than box cavity rejected before writing; generated SCAD uses relative includes (project moved = still renders); array / NaN / wrong kind = exit 4, no traceback; defaults read from one schema |
| **P74** install from the git tree (A18) | `install.sh`, `scripts/test_install.sh`, `scripts/deploy_to_canon.sh` | an untracked file in the skill dir is NOT installed; two installs give identical file lists and hashes; no rsync needed (fallback to `git archive` / tar) |
| **P75** drawing open ends (P57 rest) | `check_drawing.py`, `tests/fixtures/drawing_*` | `hole_centre` stated vs measured parity has a negative case (moved hole = FAIL); hole Ø in detail views; edges behind a section cut drawn |
| **P72** docs vs code | `scad-modeler/templates/*`, `scad-modeler/references/*.md`, `scad-modeler/SKILL.md` text only | templates/joints.json comment matches motion_sweep behaviour; assembly template header path exists; confidence table says which gates are calibrated against a physical print and which are not. No code changes |
| **P71** organic examples | `openscad-organic/**` | limb() honours d1; snap base has real snap geometry; one hull and one BOSL2 reference figure that render, each with a negative (broken landmark / thin joint) that the skill's checks catch |

## Wave 2: one at a time, in this order (they share `validate_scad.sh` / `check_behavior.py`)

1. **P62 full containment.** `check_collisions.py` (+ motion_sweep after P63 merged): a small cube fully inside a
   big one FAILs as a collision (volume test, not face intersection), also during a motion sweep.
2. **P64 mesh-resolution interval.** `check_fits.py` / `check_features.py` after P60 merged: when the facet error
   ΔD = D(1 − cos(π/n)) straddles a tolerance limit, exit 5 INCONCLUSIVE with the $fn needed.
3. **P65 one body registry.** Include the follow-ups found 2026-12-01: `check_fasteners`, `check_strength` and
   `check_relations` ignore the missing-part list that collisions now uses (A12 fix); `"spares"` in behavior.json
   locked by check_limits; same-bbox different-geometry identity by symmetric-difference volume; temp-file export
   on cache miss in `scad_render`.
4. **P66 validation record v2.** Include: `params.scad` is still listed in a single-file record (A11 rest); hashes
   via Python hashlib (Git Bash had no `shasum`, signed an empty `sources`); missing hash = error, never a signed
   empty list; checker version per result.
5. **P76 approval status (A16).** `acceptance.py`, `hooks/scad_stop_gate.py`: show the document checksum state and the
   human-approval state separately; an interactive Codex run without a human action stays "waiting"; a changed spec
   voids the approval.
6. **P78 seat obstruction + rotated slab (A6/A8 rest).** `check_bore_reachability.py`, `check_attachment.py` (after P60
   merged): an obstruction at the seat no longer shrinks the inferred width into a PASS; a rotated plain slab is not
   read as a feature.

## Wave 3: needs the Windows machine (the agent's strength)

- **P70 Windows / toolchain (A17, A19, A20).** One resolver for native OpenSCAD, bash and Python (`Scripts/python.exe`
  on Windows); `check_rules.py` without a hard `/bin/bash`; `check_step/fea/dynamics` find Python on Windows;
  project path with spaces works; `doctor.py` honours `SCAD_VENV` and really exports STL, DXF (ezdxf), STEP and runs
  a tiny FEA, reporting each capability as ok / missing / error; pinned toolchain file for reference runs; a small
  Windows smoke job in `.github/workflows/ci.yml`. Done when the same assembly validated on Linux and Windows lists
  the same sources and verdicts.
- **P68 short path for one part + four-mode experiment.** Measure first (no skill / installed skill / full
  scad-modeler / short path, same model and reasoning, rotated order, ≥3 repeats, simple part + mechanism + organic),
  then propose the routing change in `SKILL.md` with the numbers. Results under `bench/results-p68/`.

## Wave 4: smaller open ends (any time, one PR each)

| Item | Files | Done when |
|---|---|---|
| **P79** bevel undercut warning (P32 rest), after P63 merged | `motion_sweep.py` (bevel `gear_mesh`) | WARN when z/cosγ < 2/sin²α (17.1 at 20°), tanγ₁ = sinΣ/(cosΣ + z₂/z₁); fixture with a 12-tooth bevel |
| **P80** vents under 3.5 mm (P38 rest) | `check_printability.py` | a cavity vented only by a 2 mm hole WARNs (fdm) / FAILs (sla, sls) like a sealed one |
| **P81** nut vs parts (P41 rest) | `check_fasteners.py` | a nut placed inside part material or without a seat FAILs |
| **P82** examples with solid pins | `scad-modeler/examples/**` | run `validate_scad.sh --all` on every example; any that now fails on the new `max_overlap_mm3` rule gets a derived value with `"derivation"`, or a real fix; list them in the PR |
| **P83** hint wording (P39) | the fixtures that grep hints | each FAIL hint is checked for the part name and the numbers, not just presence |

## What NOT to do

- No commits to `main`, no force-push to anyone else's branch, no tags or releases.
- No paid API calls; run Codex on the ChatGPT subscription only.
- No upstream OpenSCAD report, no GitHub Pages / Sponsors settings (maintainer decides).
