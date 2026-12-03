# Rust parity status

Updated 2026-12-03. **Promotion criteria are outstanding.** The 39 mappings point to native Rust CLI commands and forward the full recorded argument vector. See the P38 pilot results for the current printability coverage.

- Rust baseline tested in the local pilots is [daed6a2](https://github.com/Altern92/scad-rust/commit/daed6a216258bc2364e88447e897431c370cbb27).
- Rust diagnostic fixes and regression assertions are in [cbae77b](https://github.com/Altern92/scad-rust/commit/cbae77ba33d40710917182c2ef77916bd2661352).
- The Rust printability build-volume port is in [542bd2f](https://github.com/Altern92/scad-rust/commit/542bd2fe8128bcb5dfa57d109d1a4d8ee0956c01).
- The remaining P38 printability geometry and layer-outline optimization are in [698cf6f](https://github.com/Altern92/scad-rust/commit/698cf6f665d44e1c38493774731ba6293f4862b8).
- Reference and replay source for the pilots is [e785e0f](https://github.com/Altern92/openscad-cad-skills/tree/e785e0fc09299ceb1e5153957c2aa8081587b8ca/parity). The files under `scad-modeler/scripts` match the freeze PR revision `1d430d4`. The pilots recorded a selection of ten fixture directories against the local toolchains. The WSL checkout came from a Git archive, so the recorder's source revision field is empty.
- The [GitHub Actions corpus run](https://github.com/Altern92/openscad-cad-skills/actions/runs/47062743114) was still in progress with zero published artifacts at the last check. [Freeze PR #21](https://github.com/Altern92/openscad-cad-skills/pull/21) was open. Full-corpus validation remains pending on both platforms.

| Python checker | Rust subcommand | Full Linux | Full Windows | Local Linux pilot | Local Windows pilot |
| --- | --- | --- | --- | --- | --- |
| acceptance.py | acceptance | not run | not run | match (1) | match (1) |
| check_assembly_sequence.py | check-assembly-sequence | not run | not run | unobserved | unobserved |
| check_assumptions.py | check-assumptions | not run | not run | unobserved | unobserved |
| check_attachment.py | check-attachment | not run | not run | unobserved | unobserved |
| check_behavior.py | check-behavior | not run | not run | unobserved | unobserved |
| check_bore_reachability.py | check-bore-reachability | not run | not run | mismatch (3 match, 1 mismatch) | mismatch (3 match, 1 mismatch) |
| check_collisions.py | check-collisions | not run | not run | match (1) | match (1) |
| check_connectivity.py | check-connectivity | not run | not run | match (3) | match (3) |
| check_dependencies.py | check-dependencies | not run | not run | unobserved | unobserved |
| check_dimensions.py | check-dimensions | not run | not run | match (18) | match (18) |
| check_drawing.py | check-drawing | not run | not run | unobserved | unobserved |
| check_dynamics.py | check-dynamics | not run | not run | unobserved | unobserved |
| check_fasteners.py | check-fasteners | not run | not run | unobserved | unobserved |
| check_fea.py | check-fea | not run | not run | unobserved | unobserved |
| check_features.py | check-features | not run | not run | unobserved | unobserved |
| check_fits.py | check-fits | not run | not run | match (2) | match (2) |
| check_intake.py | check-intake | not run | not run | unobserved | unobserved |
| check_joint_graph.py | check-joint-graph | not run | not run | unobserved | unobserved |
| check_limits.py | check-limits | not run | not run | match (1) | match (1) |
| check_margin_provenance.py | check-margin-provenance | not run | not run | unobserved | unobserved |
| check_metal_dfm.py | check-metal-dfm | not run | not run | unobserved | unobserved |
| check_metal_strength.py | check-metal-strength | not run | not run | unobserved | unobserved |
| check_param_context.py | check-param-context | not run | not run | match (1) | match (1) |
| check_plan.py | check-plan | not run | not run | unobserved | unobserved |
| check_printability.py | check-printability | not run | not run | match (44 P38 records) | match (44 P38 records) |
| check_proportions.py | check-proportions | not run | not run | unobserved | unobserved |
| check_relations.py | check-relations | not run | not run | unobserved | unobserved |
| check_rules.py | check-rules | not run | not run | unobserved | unobserved |
| check_scad_lint.py | check-scad-lint | not run | not run | match (1) | match (1) |
| check_sensitivity.py | check-sensitivity | not run | not run | unobserved | unobserved |
| check_service_envelope.py | check-service-envelope | not run | not run | unobserved | unobserved |
| check_silhouette.py | check-silhouette | not run | not run | unobserved | unobserved |
| check_stackup.py | check-stackup | not run | not run | unobserved | unobserved |
| check_step.py | check-step | not run | not run | unobserved | unobserved |
| check_strength.py | check-strength | not run | not run | unobserved | unobserved |
| check_subfeature_overlap.py | check-subfeature-overlap | not run | not run | unobserved | unobserved |
| check_topology.py | check-topology | not run | not run | match (3) | match (3) |
| motion_sweep.py | motion-sweep | not run | not run | unobserved | unobserved |
| validate_scad.sh | validate | not run | not run | match (1) | match (1) |

## Local pilot results

| Platform | Rust match | Rust mismatch | Python match | Python mismatch |
| --- | ---: | ---: | ---: | ---: |
| Linux (WSL), after fixes | 35 | 1 | 36 | 0 |
| Windows, original records with pinned OpenSCAD | 12 | 24 | 12 | 24 |
| Windows, diagnostic records with path repair | 35 | 1 | 36 | 0 |
| Windows, original records from the updated recorder | 35 | 1 | 36 | 0 |

The 24 original Windows mismatch IDs belong to both Python and Rust replays. The affected arguments retained absolute temporary paths with an 8.3 user-directory component. The recorder resolved the root to its long path before building the list of native path spellings. A scratch copy used `--records` with 46 `argv` tokens rebased to their existing captured `work/` paths. The expected observations, input blobs and comparator were unchanged. The upstream [Windows path fix](https://github.com/Altern92/openscad-cad-skills/commit/eebd1070e14949a717f385635abff2b5a77823e9) let all 36 captures replay directly in Python with the pinned OpenSCAD executable available to the fixture shims. Rust differed only on the bore unit.

Linux improved from 32 to 35 matching records after adding the STEP skip gate, the collisions distance-query summary, and the fit and bore gauge measurements. The remaining bore record on both platforms returns FAIL with diameter `10 mm` and volume `0.0161705` in both implementations. The Python message spells the volume unit `mm?`, which the replay comparator extracts as `mm`. Rust reports `mm^3`, which the comparator extracts as `mm3`.

The interference volume can be checked analytically using the [fixture geometry](https://github.com/Altern92/openscad-cad-skills/blob/e785e0fc09299ceb1e5153957c2aa8081587b8ca/scad-modeler/tests/fixtures/bore_declared_gauge/run_test.sh). The tab is 0.25 mm high, spans `y = ±0.06 mm`, and starts at `x = 4.45 mm` in its local frame. Its rotation is three multiples of the 96-sided gauge's angular step. With a 4.99 mm gauge radius, the adjacent facet limits are `x = 4.99 - |y| × tan(π/96)` over the tab. Integration gives `0.25 × (0.12 × (4.99 − 4.45) − 0.06² × tan(π/96)) = 0.016170537 mm³`. The report unit is the discrepancy. Both checkers detect the obstruction.

The final P38 candidate passed 214 Rust workspace tests in Linux release mode. Its Windows executable was cross-compiled and run natively for the P38 pilot.

## Printability pilot

Five build-volume cases from the frozen source matched on Linux and in a native Windows replay of the same captured STL inputs. Coverage includes an explicit undersized bed, a default-bed warning, a fitting part, a 90° turn hint and a different build axis. A separate CLI regression confirms that repeated `--bed` flags use the last triple, as in Python.

A separate 12-record sample exercised staircase output, bridges, support volume and overhang regions. The build-volume candidate matched two and differed on ten records. The P38 candidate matches all 12, plus a further 27 captures covering layer support, knife edges, bed contact, horizontal holes, thick sections, cavity detection, in-place gaps and thin walls. Results on each platform are **44 match, 0 mismatch, 0 not_ported, 0 error**. Windows replays the Linux-captured P38 STL inputs with the native Rust executable.

Profiling the cantilever-with-pockets fixture found over 110,000 vertices in the propagated support outline by layer 144. Applying topology-preserving simplification at a `1e-6 mm²` triangle-area tolerance removed the growth. On the same WSL host, direct checker runs for this STL measured **13.02 s Python** and **0.78 s Rust**, one run each. Both returned FAIL at layer height `33.30 mm` with `1298.5 mm²` unsupported area and `1.752 mm` minimum wall thickness. A prior Rust build exceeded the 120 s diagnostic limit.

## Mutation testing

Cargo-mutants 27.1.0 enumerated 12,860 candidates in `scad-checks`. The initial run covered five candidates. The unmutated test run passed.

| Check or module | Killed | Survived | Timed out |
| --- | ---: | ---: | ---: |
| Feature facet tolerance | 1 | 0 | 0 |
| Printability drain extrusion proof | 1 | 0 | 1 |
| STEP export header metadata | 0 | 2 | 0 |
| Total | 2 | 2 | 1 |

The STEP export test now requires the output filename and producer in the generated header. The new assertions passed on the unmutated implementation and killed both surviving STEP mutants in the library rerun. The timed-out printability mutant was also killed in the targeted library rerun. These five candidates are resolved. Added tests also killed the new bed-fit and maximum bridge-span comparison mutants. Across these runs, the pilot totals are **7 killed, 0 survived, 0 unresolved**. The other 12,855 candidates from the original inventory are untested.

## Same-machine timing

The corrected Windows pilot timed all 35 matching records with OpenSCAD 2026.06.04, Rust `cbae77b` and `--jobs 1`. One sequential pass per implementation on the same host measured Python **145.60 s** and Rust **32.32 s**. Both completed with zero mismatches on the timed subset. That is a **4.51×** wall-time speedup. Measurements include replay setup, input restoration, and checker execution.

| Checker | Cases | Python cumulative case time | Rust cumulative case time |
| --- | ---: | ---: | ---: |
| `acceptance.py` | 1 | 1.86 s | 1.05 s |
| `check_bore_reachability.py` | 3 | 8.33 s | 2.68 s |
| `check_collisions.py` | 1 | 2.27 s | 1.02 s |
| `check_connectivity.py` | 3 | 18.25 s | 2.63 s |
| `check_dimensions.py` | 18 | 67.61 s | 15.84 s |
| `check_fits.py` | 2 | 5.56 s | 2.17 s |
| `check_limits.py` | 1 | 3.67 s | 1.04 s |
| `check_param_context.py` | 1 | 1.57 s | 0.94 s |
| `check_scad_lint.py` | 1 | 1.75 s | 0.97 s |
| `check_topology.py` | 3 | 10.64 s | 2.66 s |
| `validate_scad.sh` | 1 | 24.02 s | 1.30 s |

An earlier Windows timing used ten matching cases, three serial runs per implementation, and baseline Rust `daed6a2`. All six replays exited successfully.

| Implementation | Trial 1 | Trial 2 | Trial 3 | Median |
| --- | ---: | ---: | ---: | ---: |
| Python | 29.59 s | 38.88 s | 36.59 s | 36.59 s |
| Rust | 12.74 s | 18.17 s | 10.85 s | 12.74 s |

Rust replay was 2.87× faster on the ten-case subset. Linux and full-corpus timings remain pending.
