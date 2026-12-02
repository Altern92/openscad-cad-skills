# P82 example validation on Windows

Baseline: `3fa5f1f6f010a9949786707249f591432f7f4062`. Windows, OpenSCAD 2026.06.04, Python 3.12.14, Git Bash.

The tracked `scad-modeler/examples/` directory contains one assembly, `gear_reduction`. It includes a declared pinion-to-spur gear mesh and no solid pin contact. Run from that directory with the Windows toolchain active:

```bash
bash ../../scripts/validate_scad.sh --all
```

The existing `example_gear_reduction` fixture also invokes this command on a clean copy. Its first validation returned 6. The direct run reported `render=PASS`, `connectivity=PASS`, `joints=PASS` and `behavior=PASS`. The P82 failure caused by the new `max_overlap_mm3` rule was not reproduced in the checked-in example.

The full validation encountered three independent Windows issues:

- `analytic_bounds=FAIL`: the generated OpenSCAD source referred to the project's `params.scad` with an MSYS `/tmp/...` include and native OpenSCAD could not resolve it under `--hardwarnings`.
- `limits=FAIL`: the existing approval keys use `parts/pinion.scad` and `parts/spur.scad`, while the runtime generated `parts\\pinion.scad` and `parts\\spur.scad`, leading to false reports of two new `NO_RETENTION` declarations.
- `sensitivity=FAIL`: the Python subprocess raised `FileNotFoundError [WinError 2]`, recorded by the gate as a checker crash.

The direct run also returned 6. It reported 16 passed, 3 failed, 18 not applicable and 1 advisory. `mechanics=PASS`: center distance 38.845 mm, face overlap 8.000 mm, and 0.139 mm minimum clearance at 326.20 degrees across 202 positions. Bore and bounding-box checks passed for the individual gears. No overlap allowance or lock values were changed. Re-run the same probe when P70 addresses the Windows toolchain.
