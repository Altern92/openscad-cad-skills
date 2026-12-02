# Windows audit rechecks, 2026-12-02

This checkpoint records the six T1 probes on base `e32f86051cdff4378f73fd6845d5be6c7264bab2`. Windows Git Bash, OpenSCAD 2026.06.04, Python 3.12.14. Targeted results run without new model calls.

| Probe | Result on the base commit |
| --- | --- |
| A10 | PASS. External library edits invalidate the behavior STL cache and no-cache mode bypasses poisoned cache. |
| A11 | BLOCKED by Windows receipt hashing. The fixture found an empty `sources` object. Git Bash has `sha256sum` but no `shasum`. A compatibility recheck still returned a failing receipt fixture. |
| A12 | PASS. The complete project reports collisions PASS. The empty positioned part `c` produces INCONCLUSIVE. |
| A13 | PASS in a targeted native recheck. The valid bore, solid pin and undersized bore returned 0, 3 and 3. The larger `fits` group failed later because an independent `mate()` example could not render. |
| A14 | PASS. The moving overlap fixture rejects 500 mm³ of interpenetration, still accepts the explicit press-fit control and rejects an insufficient overlap allowance. |
| A21 | The stale STL was rejected. The valid-model control on base returned PART despite a successful render, with empty mass-check output. Both cases passed in the corresponding P73 branch. |

Additional native probe: after editing an external library used by `echo_values`, a warm behavior cache returned current values of 5° and then 25°. This runs the actual ECHO exporter and parser. It does not exercise a complete kinematic-limit check.

T2 Windows regression completed all 191 groups. [Fixture results and comparison](regression.json) contain the raw exit codes, classifications, and available diagnostics. [DXF dependency rechecks](t2-dxf-rechecks.json) and [GNU sed compatibility rechecks](t2-sed-rechecks.json) are separate measurements.

The [primary mutation run](semantic-mutants-primary.json) completed all 100 fixture groups and lists 313 catalogued rows. The [Windows launcher](run-t2-semantic-windows.py) calls the upstream mutation runner and uses the same Git Bash and Python setup as the Windows regression. An initial direct Bash attempt was stopped after seven baseline-red rows, including Python exit 127. The primary run uses the corrected launcher. The [final mutation comparison](semantic-mutants.json) lists the primary, DXF and optional-venv outcomes per mutation. The DXF recheck detected all 71 selected mutations. The optional venv recheck detected the STEP mutation. Three FEA mutations remained untested because their controls failed. Across the 313 distinct mutations, 242 were detected, 70 did not reach an applicable control, and one timed out after a passing control.


T3 and T4 ran in fresh GPT-6.2-Sol hosted subagent sessions because the CLI remained unauthenticated. T3 reached 12/12 CSWA mass passes in each mode. T4 reached 5/8 in each mode with the native evaluator and 7/8 with the skill versus 6/8 without it after the Windows PWD rechecks. See the [hosted benchmark report](hosted-bench-report.md) and [evidence archive](hosted-cad-evidence.zip).
