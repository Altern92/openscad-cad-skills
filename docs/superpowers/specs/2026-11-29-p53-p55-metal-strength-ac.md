# P53 fatigue, P54 bolted joints, P55 welds — Acceptance Criteria (2026-11-29)

Tier: bounded (one new analytic checker `check_metal_strength.py`, gate `metal`, input `metal_loads.json`).
All reference numbers are computed by hand by us (arithmetic in the fixture header
`scad-modeler/tests/fixtures/metal_fatigue_bolt_weld/run_test.sh`), not taken from an AI tool.
Formulas: Shigley's Mechanical Engineering Design, 10th ed., ch. 6 / 8 / 9 (equation numbers in the docstring).

## General
- AC-G1 Given no `metal_loads.json`, when checked, then `SKIP metal`, exit 2; `validate_scad.sh` prints `CHECK_RESULT metal=SKIP`.
- AC-G2 Given a case missing a material value (Sut, Sf, Se, E) or the allowable, then exit 4 (no default).
- AC-G3 Given a failing case, then `FAIL ...` with an indented `... -- Hint: ...` line, summary
  `METAL: N case(s), K failure(s)`, exit 3, and `validate_scad.sh --all` prints `CHECK_RESULT metal=FAIL` and fails.

## P53 `"type": "fatigue"`
- AC-F1 Given steel Sut 690, Sy 580, machined, rotating bending, d 32, reliability 50, Kt 1.7, q 0.8,
  sigma_a 60 / sigma_m 40 MPa, criterion goodman, safety 2, when checked, then ka 0.798 (4.51·690^−0.265),
  kb 0.856 (1.24·32^−0.107), Se 235.5 MPa (345·0.79778·0.85580), Kf 1.560, sigma_a 93.6, sigma_m 62.4,
  n Goodman 2.05, Gerber 2.40, ASME 2.43, yield 3.72 → OK.
- AC-F2 Given sigma_a 70, then Goodman 1/(109.2/235.54 + 62.4/690) = 1.80 < 2 → FAIL; the same loads with
  criterion gerber (2.08) → OK.
- AC-F3 Given aluminium Sut 310, Sy 276, Sf 96.5 MPa at 5e8 cycles, machined, axial (kb 1, kc 0.85),
  Kt 1, sigma 30/20, then Se = 96.5·0.986·0.85 = 80.9, Goodman 2.30 → OK.
- AC-F4 Given aluminium without `Sf_mpa` or without `cycles`, or Kt > 1 without q, then exit 4
  (aluminium has no endurance limit; Se' = 0.5 Sut is never assumed for it).

## P54 `"type": "bolted_joint"`
- AC-B1 Given M12×1.75 class 10.9 (Sp 830, Sut 1040), Se 162, grip 40 (10 threaded), E 207000 for bolt and
  members, reusable preload, P 15000 N, safety 2, then At 84.27, kb 539.2 kN/mm, km 2235.2 kN/mm, C 0.194,
  Fi 52456 N, n0 4.34, nL 6.00, np 1.26, nf 3.25 → OK.
- AC-B2 Given P 40000 N, then n0 1.63 and nf 1.22 < 2 → FAIL (two Hint lines); nL 2.25, np 1.16.
- AC-B3 Given an unknown class, a class outside its tabulated size range (10.9 at M24), or no `Se_mpa`, then exit 4.

## P55 `"type": "weld"`
- AC-W1 Given two 50 mm fillets at y = ±25 (x 0..50), h 6, Fy −10000 N at x 150, electrode E70, then throat
  4.242, A 424.2 mm², J 353500 mm⁴, tau = √(88.40² + (88.40 + 23.57)²) = 142.7 MPa ≤ 0.30·482.6 = 144.8 → OK.
- AC-W2 Given h 5, then tau 171.2 > 144.8 → FAIL.
- AC-W3 Given Fz 5000 N at (25, 50), h 6, then tau = 11.79 + 23.57 = 35.4 MPa (direct + bending).
- AC-W4 Given a butt weld, plate 6, one 100 mm line, Fx 30000 N at its centre, allow 100, then throat 6.000,
  tau 50.0 → OK.
- AC-W5 Given neither `allow_mpa` nor `electrode`, then exit 4.

## Mutation
Ten semantic mutants (`tests/semantic_mutants.tsv`, `metal_*`) — Marin ka dropped, Goodman against Sy, Kt used
for Kf, aluminium assumed to have Se', joint constant ignored in separation and in bolt fatigue, wrong preload
factor, 0.707 throat dropped, secondary shear ignored, weld bending ignored — are all KILLED by the fixture.
