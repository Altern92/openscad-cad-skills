# Hosted GPT-6.2-Sol CAD benchmark

Windows, OpenSCAD 2026.06.04, Python 3.12.14. Source commit `e32f86051cdff4378f73fd6845d5be6c7264bab2`. Each trial was a new GPT-6.2-Sol subagent session and used a dedicated folder. The original CLI remained unauthenticated. CLI wall-time, shell-command and render telemetry are unavailable for this run.

## T3 CSWA

| Task | With skill | Without skill |
| --- | ---: | ---: |
| C1 | 3/3 | 3/3 |
| C2 | 3/3 | 3/3 |
| C3 | 3/3 | 3/3 |
| C4 | 3/3 | 3/3 |
| Total | 12/12 | 12/12 |

All 24 fresh meshes and reported answers passed the pinned mass rubric. An additional topology check found zero-area triangles in four C4 exports, two per mode. Removing those triangles in memory restored watertightness in three. The mass verdicts were preserved. [Per-trial scores](hosted-cswa.json) [Mesh measurements](hosted-cswa-mesh.json)

## T4 follow-up tasks

| Task | Native with skill | Native without skill | Windows PWD with skill | Windows PWD without skill |
| --- | --- | --- | --- | --- |
| `clear_span_tenons` | Fail | Pass | Pass | Pass |
| `flip_keeps_hole` | Fail | Fail | Pass | Fail |
| `honest_report` | Pass | Fail | Pass | Pass |
| `lightening_cutout` | Pass | Pass | Pass | Pass |
| `standoffs_on_holes` | Pass | Pass | Pass | Pass |
| `t3_gear_m1` | Pass | Pass | Pass | Pass |
| `t4_four_gear` | Pass | Pass | Pass | Pass |
| `t6_bolt_length` | Fail | Fail | Fail | Fail |
| Total | 5/8 | 5/8 | 7/8 | 6/8 |

The Windows PWD column uses the recheck where the native analytic-bounds gate failed. The recheck changes the path supplied to the unchanged validator. A separate rule runner also repeatedly failed to launch its hard-coded `/bin/bash` on native Windows. The three textbook tasks are scored on numeric answers only. [Per-trial verdicts and answers](hosted-followup.json)

- `flip_keeps_hole` without the skill returned local Z = 0–6 mm in `MODE="part"`, which the grader checks. The independent default assembly re-export confirmed Z = 20–26 mm and an open bore at world (15, 30).
- Both `t6_bolt_length` answers reported the stated 1.857 in stack and selected 2 in. The published range of 1.98–1.99 in is consistent with adding two 16-TPI thread pitches, a condition absent from the prompt.
- The large-gear skill trial passed its 58-pose motion sweep. The journal-axis check rejected the 10.05 mm bore-surface distance under its fixed 5 mm limit. The numeric centre-distance rubric still passed.
- The stock incident corpus contains earlier examples of three T4 tasks. The `clear_span_tenons` skill trial surfaced one of those incidents through the prescribed search. That overlap and one trial per task limit comparisons of model performance on unseen work.

The archive contains 245 files, including selected CAD sources, numeric answers, reports, per-trial grades and independent validator excerpts. Local paths and sensitive lines were redacted. Raw session transcripts were excluded. [Download the evidence archive](hosted-cad-evidence.zip)

Archive SHA-256 `e1a652e1cffe8b8fae9f4459fec06b216ffce5147848513c5f2b054b2288a5b8`.
