# P83 hint fixture verification

Baseline: `3fa5f1f6f010a9949786707249f591432f7f4062`. Windows, OpenSCAD 2026.06.04, Python 3.12.14 and Git Bash.

The 13 fixtures with explicit hint checks now tie the guidance to the affected diagnostic and its measured values when available. `relations_hint_wrong_part` survived against the original fixture and was killed by the revised one.

- Passed end to end: `relations_declared`, `attachment_elsewhere_fail`, `fasteners_nut_protrusion_fail`, `bore_reachability_wall_fail`, `printability_inplace_gap_fail`, `printability_thick_section_fail`, `drawing_bom`, `drawing_details`, `drawing_views`, `p32_bevel_apex_fail`, `slicer_oracle_stub`.
- Drawing tests used an isolated `ezdxf==1.4.5` install. The slicer stub used temporary Windows test adapters for launching its Bash stub and translating an embedded `/tmp` path. Neither adaptation was committed.
- `fits`: the changed case (i) passed; the later `mate()` render failed with the same error on the pre-change baseline.
- `step_parts`: the main fixture exercised the no-STEP cases and skipped the optional cases because its interpreter probe expects a Unix path. The changed zero-solid check passed a direct probe using the Windows STEP interpreter: status 3, `FAIL step zero.step: re-imported STEP has 0 solid(s) and 0 face(s) -- Hint: ...`.

This was a targeted run. The full regression remains for maintainer verification.
