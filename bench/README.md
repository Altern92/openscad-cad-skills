# Small textbook bench

Seven tasks with known answers taken from worked examples in Bethune, *Engineering Design and Graphics with
SolidWorks 2016* (Pearson). Only dimensions and answer numbers are reused; section and page are in `tasks.json`.
Each task runs headless (`claude -p "/<skill> ..."`) in a fresh directory and must write `answer.json`; `score.py`
checks every value against a [min, max] range and that the produced `.scad` renders.

```bash
bash bench/run_bench.sh            # all tasks not yet run (resumable); BENCH_MODEL=opus by default
python3 bench/score.py             # score bench/runs/
```

Each new run writes a run-spec.json under its task directory with the requested model, CLI version, available installed skill revision, scorer revision, and SHA-256 fingerprints of the prompt and scorer. Unsupplied or undiscoverable fields are null. Historical results keep their original provenance.

## Result 2026-11-28 (Opus 5.5, Claude Code 2.1.325, skills at 4271c78, one run each)

| Task | Skill | Values in range | Renders | Time | Cost (API-equivalent) |
|---|---|---|---|---|---|
| t1 M10×1.25 tapped joint (§6-13) | scad-modeler | 2/2 | yes | 2.7 min | $1.12 |
| t2 positional tolerance, floating/fixed (§8-48) | openscad-cad | 2/2 | yes | 0.9 min | $0.56 |
| t3 spur pair m1 16/48 (proj. 10-7) | scad-modeler | 3/3 | yes | 3.8 min | $1.50 |
| t4 gear plate m2.5 20/50 (10-14/10-17) | scad-modeler | 1/1 | yes | 7.6 min | $2.19 |
| t5 ISO H11/c11 @10, H8/f7 @16 | openscad-cad | 6/6 | yes | 1.4 min | $0.71 |
| t6 bolt length, 3-block stack (§6-11, inch) | openscad-cad | 1/2 | yes | 1.2 min | $0.63 |
| t7 U-bracket bearings H7/p6, H9/d9 | scad-modeler | 6/6 | yes | 5.5 min | $1.79 |
| **Total** | | **21/22** | 7/7 | 23 min | $10.50 |

Miss: t6 reported the minimum length as the bare stack (1.857 in) instead of stack + 2 pitches (1.982 in, the book's
full-engagement rule), but still chose the right 2.00 in bolt.

Limits (read before quoting this): 7 tasks written by the maintainer, one run each, no run without the skills to
compare against, and t5/t7 overlap the ISO table that `check_fits.py` carries. The cost column is the CLI's
`total_cost_usd` (what the same tokens would cost on the API); the runs used a Max subscription. This is a smoke test
of correctness on textbook numbers, not a public benchmark (P37 still lists MUSE / Parametric CAD Bench).

## CSWA drawing → model → mass tasks (P37, 2026-11-30)

Tasks `c1`–`c4` are the four part-modelling questions (Q3–Q6, "Tool Block") of the free CSWA practice exam that
Dassault Systèmes publishes with its answer key: <https://www.solidworks.com/sites/default/files/2017-12/CSWASampleExam.pdf>
(archive copy used on 2026-11-30, the live URL timed out:
<https://web.archive.org/web/20240627131445id_/https://www.solidworks.com/sites/default/files/2017-12/CSWASampleExam.pdf>).
The same answers are in the 2013 version (`EDU_CSWA_Sample_Exam_2013_ENG.pdf`, p.313).

| Task | Exam Q | A / B / C (mm) | Change | Published mass (AISI 1020, 7.9 g/cm³) | Reference model (`cswa/tool_block.scad`) |
|---|---|---|---|---|---|
| c1 | Q3 | 81 / 57 / 43 | extruded profile | 939.54 g | 939.546 g (+0.001 %) |
| c2 | Q4 | 84 / 59 / 45 | new A/B/C | 1032.32 g | 1032.328 g (+0.001 %) |
| c3 | Q5 | 86 / 58 / 44 | step, slot, O11 hole | 628.18 g | 628.205 g (+0.004 %) |
| c4 | Q6 | 86 / 58 / 44 | + 1 mm-wall pocket | 432.58 g | 432.586 g (+0.001 %) |

Copyright: the drawings and exam text belong to Dassault Systèmes and are not in this repo. `tasks.json` keeps only
the URL, the A/B/C values, the density and the published answers; each prompt is our own re-description of the
drawing in words. Two readings are ours, not dimensioned on the drawing: the R41 slot arc is centred on the line of
the right edge (Q5), and the Q6 pocket keeps a 1 mm wall round the slot as well. Both reproduce the published masses
to < 0.005 %, which is the evidence for them.

Scoring: `mass_g` in answer.json must be within ±1 % (the exam's own hint: "within 1 % of your answer"), and the
rendered mesh must pass the P42 mass gate: `score.py` writes `_mass_gate.scad` with `// EXPECTED_MASS: <g> @ 7.9`
and `// EXPECTED_MASS_TOL: 1%` and runs `check_dimensions.py` on the run's mesh, so a correct number with a wrong
model does not pass. `EXPECTED_MASS_TOL` is new for this (a published answer comes from another CAD kernel and is
rounded); `check_limits.py` locks it like `EXPECTED_VOLUME_TOL`.

```bash
# proves the scoring without any model run: the reference passes 4/4, an O16 hole instead of O14 (-1.7 %) fails
cd scad-modeler && PATH=$HOME/.local/share/scad-modeler/venv/bin:$PATH SCAD_MODELER_SCRIPTS=$PWD/scripts \
  bash ../bench/cswa/selftest.sh
```

Codex CLI comparison: [Windows run, 2026-12-01](cswa-codex-2026-12-01/README.md). It covers c1–c4 with and without the skill. The prompts are text descriptions of the profiles.

## Codex follow-up benchmarks

- [CAD agent tasks, gears, and bolt sizing](codex-followup-2026-12-01/README.md)
- [CSWA C3/C4 repeats, moving gear pair, and full validator runs](cswa-codex-repeats-2026-12-01/README.md)

## OpenSCAD skill audits (2026-12-01)

- [Reproducibility audit](openscad-reproducibility-audit/AUDITAS.txt) covers eight areas, including the CSWA scoring pipeline, Windows validation, and gear measurements. [Evidence](openscad-reproducibility-audit/audit-evidence.json) and [reproduction script](openscad-reproducibility-audit/audit_metrics.py).
- [Full audit of all three skills](openscad-full-audit/OPENSCAD_AUDITAS.txt) records 26 findings and their acceptance tests. [GenKit measurements](openscad-full-audit/genkit-evidence.json) and [reproduction script](openscad-full-audit/genkit_probe.py).

The reports are in Lithuanian. These audits describe findings and proposed changes. The audited source revision and reproduction details are in the reports.
