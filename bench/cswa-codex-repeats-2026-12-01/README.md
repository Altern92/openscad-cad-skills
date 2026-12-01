# CSWA repeats, gear motion, and validator regression

Windows run on 2026-12-01. The 12 CSWA trials reused the original C3 and C4 prompts, with three fresh Codex sessions per task and condition. The scorer checked both the reported mass and the mass measured from the exported STL. See the [original run](../cswa-codex-2026-12-01/README.md) and [eight-task follow-up](../codex-followup-2026-12-01/README.md).

| CSWA case | Full passes with `scad-modeler` | Full passes without skills |
| --- | ---: | ---: |
| C3 repeats | 2/3 | 1/3 |
| C4 repeats | 1/3 | 0/3 |
| All repeats | 3/6 | 1/6 |
| Repeats and original C3/C4 runs | **3/8** | **3/8** |

The C3 prompt places the R41 circle on a vertical centre line and specifies a crossing point. These constraints allow two centres. Different runs chose different branches and produced approximately 628.18 g or 783.78 g. The shorter series favored the skill arm. The full set was tied.

## Spur-gear motion

Both arms modeled an 11-tooth pinion and a 66-tooth spur and chose the same centre spacing of 38.845 mm. An independent checker sectioned both exported meshes at their midplanes and rotated the pair at the submitted reduction ratio. Both models had zero tooth overlap across 361 sampled positions. The skill arm met the bore tolerance with about 5.001 mm. The control arm's area-equivalent bore was 4.936 mm, outside the ±0.04 mm tolerance. The separate oracle accepted reference geometry at 38.845 mm and detected overlap when the gears were moved to 38.5 mm.

## Deterministic validation

- **Pipeline:** all 35 seeded defects were caught after environment rechecks. Eight of nine controls passed. The loose-spare control passed the joint exemption but failed the assembly behavior check, which still required that body to be held.
- **Regression:** 154 of 188 fixture groups returned success, 31 returned failure, and three timed out in the primary Windows run. Some groups use success to report a platform skip. The `GenKit` group ran 59 internal cases and reported 58 passes, with `asm_box_lid` failing on assembly render.
- Several initial failures were recovered by separate Windows rechecks. The observed issues included BSD `sed` syntax, native OpenSCAD executable discovery, pipe input, and optional `ezdxf` dependencies. The FEA accuracy retry failed at a `gmsh` DLL load with Windows invalid-handle error. The raw counts and rechecks are retained separately.

## Evidence and tools

| Evidence | Contents |
| --- | --- |
| [Comparison summary](comparison-summary.json) | Aggregated CSWA and gear results and expected outcome for each pipeline case |
| [CSWA scores](results.json) and [12-run evidence](cswa-repetitions.tgz) | Per-trial answer and STL mass, rendered inputs and outputs, prompts, and logs |
| [Gear evidence](gear-motion-evidence.tgz) | Both runs, reference and jam controls, geometry, and independent measurements |
| [Pipeline evidence](pipeline-cases.tgz) | Full 44-case matrix, controls, source models, and retries |
| [Regression scores](regression-results.json), [188 fixture logs](regression-fixture-logs.tgz), and [rechecks](regression-recheck-logs.tgz) | Full raw outcome matrix and separate portability, drawing, and capability diagnostics |
| [Rerun launcher](repeat.py), [gear grader](gear_pair.py), [pipeline launcher](pipeline_win.py), [regression launcher](regression_win.py), and [Windows staging diff](windows-test-environment.patch) | Local tools and recorded test-environment adaptations |

The repeat launcher uses the temporary prompts and pinned skill copy produced by the [original harness](../cswa-codex-2026-12-01/codex_bench.py). Generate those prompts first with the original harness's `--dry-run` option on the pinned checkout. The staging diff records the Windows changes used during the suite. Replace the redacted machine paths with local equivalents before using it as a guide.

Public evidence retains the test outputs and removes local account paths, session identifiers, credentials, validation receipts, and regenerable caches. PNG metadata is stripped.
