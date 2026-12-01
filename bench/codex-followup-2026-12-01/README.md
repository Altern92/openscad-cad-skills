# Codex follow-up on OpenSCAD tasks

Windows run on 2026-12-01. The comparison used Codex CLI 0.171.0-alpha.13.2, the same default model and CAD tools in both arms, fresh task directories, and fixed grading criteria. The skill arm explicitly received `openscad-cad` and `scad-modeler` instructions. Both arms had access to the same validator. The gear and bolt textbook tasks were graded on their numeric answers.

| Task | With skills | Without skills |
| --- | --- | --- |
| Hinged box motion and report | Pass | Pass |
| Frame span and tenons | Pass after Windows validator recheck | Pass |
| Standoffs over clearance holes | Pass | Pass |
| Flipped bracket and world-coordinate hole | Pass | Pass |
| Through cutout in shelf | Pass | Pass after Windows validator recheck |
| Module-1 gear dimensions | Pass | Pass |
| Four-gear centre distance | Pass | Pass |
| Bolt length | Minimum outside reference range | Minimum outside reference range |
| **Total after rechecks** | **7/8** | **7/8** |

The original automated results were 6/8 in each arm. The frame failure was caused by the Windows path in the analytic preflight include. The shelf validator exited at the environment gate in the original grading run. Both submitted models passed the direct validator rechecks. Both bolt answers selected a standard 2-inch bolt and reported a 1.857-inch minimum. The reference minimum is about 1.982 inches, which includes two protruding threads. That condition is implicit in the task text.

The four separately run regression fixtures (hinge motion, deep penetration, full screw engagement, and a screw bottoming out in a blind hole) all passed. In the first pipeline attempt the control timed out. A Windows include-path fix exposed two missing assembly declarations in the fixture, retention and behavior. The [later pipeline run](../cswa-codex-repeats-2026-12-01/README.md) corrected the control fixture and ran all cases.

## Evidence

- [Agent runs](agent-runs.tgz) contains both arms' prompts, Codex events, answers, reports, source models, available meshes and renders, and grader output for all 16 runs.
- [Raw agent scores](agent-results.json), [frame recheck](clear-span-win-recheck.log), [shelf recheck](lightening-win-recheck.log), and [four fixture results](fixtures.log) preserve the distinction between original grading and successful retries.
- [Pipeline diagnostic cases](pipeline-diagnostics.tgz) and [control log](pipeline-control-fixed.log) show the initial Windows and fixture failures.
- [Windows runner](benchmark.py) uses the [original Codex harness](../cswa-codex-2026-12-01/README.md). See the [CSWA repeats and motion test](../cswa-codex-repeats-2026-12-01/README.md) for the later comparisons.

Public evidence has redacted local account paths and session identifiers. Archives exclude authentication files, validation receipts, and regenerable caches.
