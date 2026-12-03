# Rust parity status

Updated 2026-12-03. **Promotion criteria are outstanding.** The 39 mappings point to native Rust CLI commands and forward the full recorded argument vector. The Rust printability CLI lacks Python's `--bed` and `--layer` options.

- Rust baseline tested in the local pilots is [daed6a2](https://github.com/Altern92/scad-rust/commit/daed6a216258bc2364e88447e897431c370cbb27).
- Rust diagnostic fixes and regression assertions are in [cbae77b](https://github.com/Altern92/scad-rust/commit/cbae77ba33d40710917182c2ef77916bd2661352).
- Reference and replay source for the pilots is [e785e0f](https://github.com/Altern92/openscad-cad-skills/tree/e785e0fc09299ceb1e5153957c2aa8081587b8ca/parity). The pilots recorded a selection of ten fixture directories against the local toolchains. The WSL checkout came from a Git archive, so the recorder's source revision field is empty.
- Full-corpus results await the Linux and Windows archives from [GitHub Actions](https://github.com/Altern92/openscad-cad-skills/actions/runs/47062743114) and the frozen revision from [PR #21](https://github.com/Altern92/openscad-cad-skills/pull/21). Obtain a clean Python replay for each before interpreting Rust mismatches.

| Python checker | Rust subcommand | Full Linux | Full Windows | Local Linux pilot after fixes | Local Windows pilot with path repair |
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
| check_printability.py | check-printability | not run | not run | unobserved | unobserved |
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

The 24 original Windows mismatch IDs belong to both Python and Rust replays. The affected arguments retained absolute temporary paths with an 8.3 user-directory component. The recorder resolves the root to its long path before building the list of native path spellings. A scratch copy used `--records` with 46 `argv` tokens rebased to their existing captured `work/` paths. The expected observations, input blobs and comparator were unchanged. The unmodified corpus remains the official input format.

Linux improved from 32 to 35 matching records after adding the STEP skip gate, the collisions distance-query summary, and the fit and bore gauge measurements. The remaining bore record on both platforms returns FAIL with diameter `10 mm` and volume `0.0161705` in both implementations. The Python message spells the volume unit `mm?`, which the replay comparator extracts as `mm`. Rust reports `mm^3`, which the comparator extracts as `mm3`.

The interference volume can be checked analytically using the [fixture geometry](https://github.com/Altern92/openscad-cad-skills/blob/e785e0fc09299ceb1e5153957c2aa8081587b8ca/scad-modeler/tests/fixtures/bore_declared_gauge/run_test.sh). The tab is 0.25 mm high, spans `y = ±0.06 mm`, and starts at `x = 4.45 mm` in its local frame. Its rotation is three multiples of the 96-sided gauge's angular step. With a 4.99 mm gauge radius, the adjacent facet limits are `x = 4.99 - |y| × tan(π/96)` over the tab. Integration gives `0.25 × (0.12 × (4.99 − 4.45) − 0.06² × tan(π/96)) = 0.016170537 mm³`. The report unit is the discrepancy. Both checkers detect the obstruction.

The candidate passed 210 Rust workspace tests in Linux release mode. The same candidate was cross-compiled for Windows and executed there for both Windows replay runs.

## Mutation testing

Cargo-mutants 27.1.0 enumerated 12,860 candidates in `scad-checks`. The initial run covered five candidates. The unmutated test run passed.

| Check or module | Killed | Survived | Timed out |
| --- | ---: | ---: | ---: |
| Feature facet tolerance | 1 | 0 | 0 |
| Printability drain extrusion proof | 1 | 0 | 1 |
| STEP export header metadata | 0 | 2 | 0 |
| Total | 2 | 2 | 1 |

The STEP export test now requires the output filename and producer in the generated header. The new assertions passed on the unmutated implementation and killed both surviving STEP mutants in the library rerun. The timed-out printability mutant was also killed in the targeted library rerun. Final pilot totals are **5 killed, 0 survived, 0 unresolved**. The other 12,855 candidates from the inventory are untested.

## Same-machine timing

The corrected Windows pilot timed all 35 matching records with OpenSCAD 2026.06.04, Rust `cbae77b` and `--jobs 1`. One sequential pass per implementation on the same host measured Python **145.60 s** and Rust **32.32 s**. Both completed with zero mismatches on the timed subset. That is a **4.51×** wall-time speedup. Measurements include replay setup, input restoration, and checker execution.

An earlier Windows timing used ten matching cases, three serial runs per implementation, and baseline Rust `daed6a2`. All six replays exited successfully.

| Implementation | Trial 1 | Trial 2 | Trial 3 | Median |
| --- | ---: | ---: | ---: | ---: |
| Python | 29.59 s | 38.88 s | 36.59 s | 36.59 s |
| Rust | 12.74 s | 18.17 s | 10.85 s | 12.74 s |

Rust replay was 2.87× faster on the ten-case subset. Linux and full-corpus timings remain pending.
