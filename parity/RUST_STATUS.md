# Rust parity status

Updated 2026-12-03. **Promotion criteria are outstanding.** The 39 mappings point to native Rust CLI commands and forward the full recorded argument vector. The Rust printability CLI lacks Python's `--bed` and `--layer` options.

- Rust baseline tested in the local pilots is [daed6a2](https://github.com/Altern92/scad-rust/commit/daed6a216258bc2364e88447e897431c370cbb27).
- Reference and replay source for the pilots is [e785e0f](https://github.com/Altern92/openscad-cad-skills/tree/e785e0fc09299ceb1e5153957c2aa8081587b8ca/parity). The pilots recorded a selection of ten fixture directories against the local toolchains. The WSL checkout came from a Git archive, so the recorder's source revision field is empty.
- Full-corpus results await the Linux and Windows archives from [GitHub Actions](https://github.com/Altern92/openscad-cad-skills/actions/runs/47062743114) and the frozen revision from [PR #21](https://github.com/Altern92/openscad-cad-skills/pull/21). Obtain a clean Python replay for each before interpreting Rust mismatches.

| Python checker | Rust subcommand | Full Linux | Full Windows | Local Linux pilot | Local Windows pilot |
| --- | --- | --- | --- | --- | --- |
| acceptance.py | acceptance | not run | not run | match (1) | match (1) |
| check_assembly_sequence.py | check-assembly-sequence | not run | not run | unobserved | unobserved |
| check_assumptions.py | check-assumptions | not run | not run | unobserved | unobserved |
| check_attachment.py | check-attachment | not run | not run | unobserved | unobserved |
| check_behavior.py | check-behavior | not run | not run | unobserved | unobserved |
| check_bore_reachability.py | check-bore-reachability | not run | not run | mismatch (3 match, 1 mismatch) | mismatch (0 match, 4 mismatch) |
| check_collisions.py | check-collisions | not run | not run | mismatch (0 match, 1 mismatch) | mismatch (0 match, 1 mismatch) |
| check_connectivity.py | check-connectivity | not run | not run | match (3) | match (3) |
| check_dependencies.py | check-dependencies | not run | not run | unobserved | unobserved |
| check_dimensions.py | check-dimensions | not run | not run | match (18) | mismatch (3 match, 15 mismatch) |
| check_drawing.py | check-drawing | not run | not run | unobserved | unobserved |
| check_dynamics.py | check-dynamics | not run | not run | unobserved | unobserved |
| check_fasteners.py | check-fasteners | not run | not run | unobserved | unobserved |
| check_fea.py | check-fea | not run | not run | unobserved | unobserved |
| check_features.py | check-features | not run | not run | unobserved | unobserved |
| check_fits.py | check-fits | not run | not run | mismatch (1 match, 1 mismatch) | mismatch (0 match, 2 mismatch) |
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
| check_topology.py | check-topology | not run | not run | match (3) | mismatch (0 match, 3 mismatch) |
| motion_sweep.py | motion-sweep | not run | not run | unobserved | unobserved |
| validate_scad.sh | validate | not run | not run | mismatch (0 match, 1 mismatch) | mismatch (0 match, 1 mismatch) |

## Pilot results before Rust fixes

| Platform | Rust match | Rust mismatch | Python match | Python mismatch |
| --- | ---: | ---: | ---: | ---: |
| Linux (WSL) | 32 | 4 | Pending | Pending |
| Windows | 10 | 26 | 11 | 25 |

The Windows Python reference also diverged on 25 of the same records. Recorded arguments for affected checkers retained absolute temporary directory paths. The validation script reference replay also changed gates after reconstructing the case. The remaining Windows Rust-only mismatch was the collisions output.

The Linux Rust mismatches covered a missing STEP skip gate, the collisions distance-query summary, the fit obstruction volume and the bore gauge measurements. The captured Python bore obstruction message spells the cubic unit `mm?`, which the replay comparator extracts as `mm`. Rust can emit the calculated volume with a cubic unit. The reference label or corpus parser needs resolution before that record can match under the exact-unit comparator. The observed obstruction is a FAIL on both implementations.

## Mutation testing

Cargo-mutants 27.1.0 enumerated 12,860 candidates in `scad-checks`. A five-mutation pilot covered one feature tolerance mutation, two printability mutations and two STEP header mutations. Results and any survivor test follow-up are pending completion.

## Same-machine timing

Windows, 10 cases which reproduced against both implementations, three serial replays per implementation, `--jobs 1`. End-to-end wall time includes replay setup, temporary file restoration and program execution. All six timed replays exited successfully.

| Implementation | Trial 1 | Trial 2 | Trial 3 | Median |
| --- | ---: | ---: | ---: | ---: |
| Python | 29.59 s | 38.88 s | 36.59 s | 36.59 s |
| Rust | 12.74 s | 18.17 s | 10.85 s | 12.74 s |

Rust replay was 2.87× faster on this matched Windows subset. Linux and full-corpus timings remain pending.
