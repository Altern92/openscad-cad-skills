# Test plan for the external Codex agent (2026-12-02)

Goal: measure what the P0 fixes from the 2026-12-01 audit changed. Same machine, tools and Codex model as the
2026-12-01 runs in `bench/cswa-codex-2026-12-01/` and `bench/cswa-codex-repeats-2026-12-01/`, so the numbers compare.

## Ground rules

1. Test the commit `main` points to when you start (`git rev-parse HEAD`). It contains fixes A10, A11, A12, A13, A14
   and A21 (see `NEXT.md` §4). Do not change skill code. A Windows workaround goes into `windows-env.patch`
   in the results folder, not into the code.
2. Write the results into **`bench/results-2026-12-02/`** on a **new branch `results-2026-12-02`**, push that branch,
   **do not push to main**. Remove user paths, session IDs and keys, as you did last time.
3. Keep the first attempt and every recheck as separate rows. State the denominators. Count PASS, FAIL, SKIP,
   TIMEOUT and ENV-ERROR separately; a group that exits 0 but prints SKIP is SKIP, not PASS.
4. Use one fixed Codex model and reasoning setting for all runs; write them into `run-spec.json` (model, reasoning,
   CLI version, commit, OS, OpenSCAD version and backend, Python version, sha256 of each prompt).

## T1. The audit probes, now on the fixed code (must change from PASS to FAIL or INCONCLUSIVE)

Build each probe from the geometry in `bench/openscad-full-audit/OPENSCAD_AUDITAS.txt`, section
"Papildomų vietinių zondų geometrija", plus these:

| ID | Probe | Expected now |
|---|---|---|
| A10 | library on OPENSCADPATH changes cube(10) → cube(20); run check_behavior twice, also with `SCAD_NO_CACHE=1` | the second run sees the 20 mm cube |
| A11 | parts a = cube(10), b = cube(50), both declare 10; `validate_scad.sh parts/a.scad` | `build/.validation_state.json` sources list only a.scad (and files it includes) |
| A12 | three parts, part c's PART branch empty, c overlaps a and b | `collisions=INCONCLUSIVE`, names c |
| A13 | Ø10 pin; real Ø10.2 hole, solid Ø10.2 cylinder, real Ø9.6 hole | PASS, FAIL, FAIL |
| A14 | joint a–b, second pose interpenetrates 500 mm³ | `MOVES` FAIL with the volume |
| A21 | old correct `_score.stl`, broken model, no assembly.scad; `bench/score.py` | mass gate FAIL, no points |

Write `probes.json`: one row per probe with expected, observed, exit code, the key output lines.

## T2. Full regression on Windows

Run the full suite exactly as in `bench/cswa-codex-repeats-2026-12-01/regression_win.py`. Write `regression.json`
with one row per fixture group: status (PASS / FAIL / SKIP / TIMEOUT / ENV-ERROR), seconds, and the first failing
line. Compare with 2026-12-01 (154 exit 0, 31 failed, 3 timed out): which groups changed and why. Also run the
semantic mutants and report killed / survived / not-run counts.

## T3. CSWA c1–c4, with and without the skill

C3's prompt now states which R41 centre is meant (above the part). `bench/score.py` no longer scores a stale or
guessed mesh.

- 4 tasks × 2 modes (scad-modeler skill / no CAD skills) × **3 repetitions** = 24 runs, each in a fresh Codex
  session and a fresh folder. Run modes in alternating order (skill, noskill, noskill, skill, ...).
- Use the prompts from `bench/tasks.json` at the tested commit. Score with `bench/score.py` from the same commit.
- Per run record: points (answer and mesh), reported mass, mesh mass, wall time, number of shell commands the agent
  ran, number of OpenSCAD renders, exit status. Write `cswa.json` and a summary table per task and mode.

## T4. (only if time is left) The eight follow-up tasks

Rerun `bench/codex-followup-2026-12-01/benchmark.py`, both modes, one repetition, same recording as T3.

## Final report

`bench/results-2026-12-02/README.md`, max one page, plus the JSON files and an evidence archive. Answer
plainly:

1. Which of the 6 probes now behave as expected? Which do not, with output?
2. Regression: counts per status, the groups that changed since 2026-12-01.
3. CSWA: full passes per task and mode out of 3, median time and commands per mode.
4. Anything that broke, that you had to work around, or that you could not run, and why.
