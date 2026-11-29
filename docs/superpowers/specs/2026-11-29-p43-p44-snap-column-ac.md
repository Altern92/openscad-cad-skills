# P43 snap-fit cantilever + P44 column buckling — Acceptance Criteria (2026-11-29)

Tier: bounded (two new `loads.json` case types in `check_strength.py`). Approval: maintainer's
"Daryk tas užduotis iš eilės" (2026-11-29) for the NEXT.md queue in priority order.
All reference numbers below are computed by us (not taken from an AI tool).

## P43 `"type": "snap"` (analytic, no mesh)
Fields: `length_mm` L, `thickness_mm` h (root), `width_mm` b, `deflection_mm` y, `E_mpa`, optional
`max_strain` (datasheet), `lead_angle_deg` α + `friction` μ (both or neither), `max_mate_force_N`,
`beam_axis`, `print_up`, `material` (for the layer ratio).
Formulas (Bayer MaterialScience "Snap-Fit Joints for Plastics", constant rectangular section):
ε = 1.5 y h / L²; P = b h² E ε / (6 L) (= b h³ E y / (4 L³)); W = P (μ + tanα) / (1 − μ tanα).

- AC-1 Given y 1.2, h 1.5, L 15, b 5, E 2000, max_strain 0.02, when checked, then ε 0.0120, P 3.00 N, OK.
- AC-2 Given the same with L 8, then ε 0.0422 > 0.02 → FAIL with a Hint.
- AC-3 Given α 30°, μ 0.3 on AC-1, then mating force 3.18 N; with `max_mate_force_N` 3 → FAIL.
- AC-4 Given no `max_strain`, then WARN (strain printed, not judged), never FAIL, never silent OK.
- AC-5 Given `beam_axis` within 30° of `print_up` (beam stands up, bending crosses the layers), then the
  allowed strain is scaled by z_mpa / xy_mpa of the material (PETG 36/43) — ours, derived: the
  datasheet strain is for in-layer bending. AC-1 numbers with L 13.5 and max_strain 0.017:
  ε 0.01481 → flat OK; upright allowed 0.017·36/43 = 0.01423 → FAIL.
- AC-6 Given h ≤ 0, L ≤ 0, y ≤ 0, or α without μ, then exit 4 (usage).

## P44 `"type": "column"` (mesh section)
Fields: `part`, `from`, `to` (column ends, assembly coords), `force_N` (axial compression, number),
`K` (effective length factor: 2 free-fixed, 1 pinned-pinned, 0.7 fixed-pinned, 0.5 fixed-fixed),
`E_mpa`, `print_up`, `material`, `safety`, `reach`.
Section: the positioned mesh cut every 1 mm between the ends (same single-piece rule as the beam
check); weakest station = smallest I_min (principal), its A. Yield σy = material strength (Z when the
column axis is within 30° of print_up, else X-Y). Slenderness λ = K L / r, r = √(I_min / A),
λc = √(2π² E / σy). Euler P = π² E I / (K L)² when λ ≥ λc, else Johnson A (σy − σy² λ² / (4π² E))
(Shigley ch. 4). FAIL when F > P / safety. Solid-section assumption (infill lowers I) is printed.

- AC-7 Given a 4×4×120 mm strut along Z, PLA Basic (Z 28), E 3500, K 1, safety 1, then I 21.33,
  λ 103.9 ≥ λc 49.7, Euler P 51.2 N; F 60 → FAIL, F 40 → OK.
- AC-8 Given K 0.5 on the same strut, then P 204.7 N.
- AC-9 Given a 4×4×20 strut (λ 17.3 < λc), then Johnson P 420.8 N.
- AC-10 Given a part that does not connect the two ends, then FAIL "no material".
- AC-11 Given K ≤ 0 or E ≤ 0 or force ≤ 0, then exit 4.

## Negative cases (semantic mutants, each must be KILLED)
snap_no_strain_check, snap_mate_friction_ignored, snap_layers_ignored, column_euler_always,
column_k_ignored, column_max_I (uses I_max instead of I_min).
