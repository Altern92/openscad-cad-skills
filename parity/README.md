# Python / Rust parity

The Python checkers are the expected implementation until a reproducer proves a reference defect. See [FREEZE.md](../FREEZE.md).

## Record and replay

Run from the repository root with the reference OpenSCAD, Python mesh dependencies and Bash ready. Windows needs Git Bash available through `SCAD_BASH`. The two CI jobs use the pinned toolchain in [toolchain.json](toolchain.json).

```bash
python parity/record.py
python parity/replay.py --impl python
python parity/replay.py --impl rust --map parity/rust_map.json
```

The recorder runs `scad-modeler/tests/run_all.sh` in an isolated copy. The Python startup hook and Bash startup hook intercept CLI checkers without editing their source. It records nested calls and checks copied into fixture workspaces. The original suite exit code and hook failures are reported independently. A fixture may intentionally exercise an error, so a recorded nonzero checker code is valid reference data.

Each platform directory contains:

- `env.json` records OpenSCAD, backend, Python, trimesh, source revision, suite result and capture counts.
- `records.jsonl` contains checker argv, working directory, environment, directory paths, file digests, exit code, verdict lines and measurements.
- `corpus/<sha256>` holds deduplicated input bytes. `manifest.json` lists the blob sizes and hashes and the records hash.
- `suite.log` records the suite result. `report.json` records the replay comparison.

Each call snapshots the project directories and files visible before it runs, including empty directories and build outputs. Replay creates a clean case workspace and restores that call's snapshot. Existing STL inputs are copied from the blobs. The validation front end can render when that is itself part of the recorded command. A corpus is tied to its source revision and platform. Use `--corpus` to select an extracted artifact and `--repo` to select the corresponding source checkout. Use `--records` only for testing an alternative oracle.

Absolute paths inside the recorder's repository, working tree and library roots are encoded as corpus-relative `@/repo`, `@/work`, and `@/libN` paths. Existing relative argv paths remain relative to the recorded cwd. Replay restores the path layout and rebases references in text files. Interpreter overrides and machine-local credential paths are represented without exporting their values.

FEA and STEP fixtures with mock launchers include their adjacent test inputs in the archive.
For a recording that used an installed solver, supply the matching local environment with
`--fea-venv <dir>` or `--step-venv <dir>` (or their `SCAD_*_VENV` equivalents).
If it is unavailable, the case is reported as `ENV-SKIP` and leaves parity incomplete.
File modification times and the behavior renderer's pre-existing cache hits are preserved
in newly recorded cases.

## Rust mappings

Each key is a Python checker filename. Use `"missing"` until the corresponding Rust implementation is available. The map defaults unlisted checkers to `"missing"`.

```json
{"subcommand": ["dimensions"], "argv": ["{argv}"], "replace": {"--stl": "--mesh"}}
```

The optional `argv` template can insert the entire recorded argv with `{argv}` or select a zero-based token with `{arg:0}`. Other strings are literal tokens, with corpus-relative paths expanded. The final optional substitutions apply to exact argument tokens. Commands are passed as argv without evaluating a shell.

Replay requires an exact exit code and an exact set of machine-readable `CHECK_RESULT name=STATUS` lines. Reported quantities are compared in order with absolute tolerance `0.001` mm or mm3 and relative tolerance `0.000001` for mass or inertia. A missing Rust implementation contributes `not_ported`. Mismatches and execution errors produce a nonzero replay exit.

## Artifacts

Run the workflow manually with the full reference SHA selected by the maintainer. Before the workflow is on the default branch, pushing that SHA in parity/reference-sha.txt to agent/parity-corpus-run starts the same two jobs. The Linux and Windows jobs both install the reference FEA and STEP environments, upload a platform archive, and publish the Python replay totals including ENV-SKIP. A missing replay report or any ENV-SKIP fails the job. For payloads larger than 50 MB, retain the archive as a release asset after the maintainer selects the release; only the checksummed manifest belongs in Git. Neither the workflow nor the recording tools create tags or releases.
