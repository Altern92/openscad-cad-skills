# CSWA Tool Block benchmark on Codex CLI

Run on 2026-12-01 on Windows, with OpenSCAD 2026.06.04 (Manifold), Python 3.12.14 and Codex CLI 0.171.0-alpha.13.2. The CLI used ChatGPT sign-in and reported the default model as `gpt-5.6-luna`.

| Task | Reference | With `scad-modeler` | Without CAD skills |
| --- | ---: | ---: | ---: |
| c1 (Q3) | 939.54 g | 939.54 g, 2/2 | 939.54 g, 2/2 |
| c2 (Q4) | 1,032.32 g | 1,032.32 g, 2/2 | 1,032.32 g, 2/2 |
| c3 (Q5) | 628.18 g | 783.78 g, 0/2 | 628.18 g, 2/2 |
| c4 (Q6) | 432.58 g | 425.66 g, 0/2 | 434.67 g, 2/2 |
| **Total** | | **4/8 in 29:50** | **8/8 in 8:52** |

Each task earned one point for the reported mass and one for the mass measured from the exported STL. Both checks used the published ±1% tolerance. Times are the summed CLI wall times for the four tasks in each arm. The skill arm includes validation work and Windows path workarounds.

## Method

- Both arms used the same four text prompts from `bench/tasks.json` at `84c2bd5759a80b352dcf0cfb20549ca928d23b0c`, the same model and CAD tools, and a fresh CLI session and directory for each task.
- The skill arm also received the pinned `scad-modeler` workflow and its companion `openscad-cad` skill. The staged rules checker was adapted to invoke Git Bash on Windows. Automatic discovery of the installed OpenSCAD skills was disabled in both arms. A prompt diagnostic confirmed that the installed CAD skills disappeared from the control context.
- The dry run generated eight prompts without a model call. The text-only CLI probe succeeded. The first task attempt stopped when the CLI tried to request command approval noninteractively. The run restarted after a read/write probe validated the existing Windows sandbox configuration.
- The original scorer selected `params.scad` for c2 and c3 in the skill arm because it sorted before the real model. This gave 3/8 with the skill and 8/8 without. The corrected selector tries `assembly.scad` first, then a model under `parts/`, then the original fallback. With that selector, all eight models rendered. The skill-arm c3 and c4 still missed the STL mass tolerance.
- This is one run per task and condition on one Windows machine. It measures the four Tool Block tasks under this setup.

## Evidence and reproduction

- [Evidence archive](rezultatai.tgz) contains all eight prompts, answers, models, scoring meshes, available renders, Codex JSONL transcripts, and timing and validation logs. Local user paths and session identifiers are redacted. Duplicate build caches and local validation receipts are omitted.
- Corrected score reports are available for [skill](score_skill.txt) and [control](score_noskill.txt). Reports using the original file selector are available for [skill](score_skill_upstream.txt) and [control](score_noskill_upstream.txt).
- [Windows runner](codex_bench.py) uses the pinned checkout and scores existing runs with `--score-only`. A Windows setup needs Codex CLI signed in with ChatGPT, Git and Git Bash on PATH or configured, OpenSCAD with Manifold, and Python with the validation dependencies from `requirements.txt`.

From the repository root, prepare a detached checkout for the benchmark source. In the same PowerShell session, set `OPENSCAD` to `openscad.com`, `OPENSCAD_REAL` to the same executable, `SCAD_PYTHON` to the validation environment's `python.exe`, `SCAD_BASH` to Git Bash, and `OPENSCADPATH` to the CAD libraries directory. The script uses the CLI's existing elevated Windows sandbox configuration.

```powershell
git worktree add --detach ../cswa-pinned 84c2bd5
& $env:SCAD_PYTHON bench/cswa-codex-2026-12-01/codex_bench.py --source ../cswa-pinned --dry-run
& $env:SCAD_PYTHON bench/cswa-codex-2026-12-01/codex_bench.py --source ../cswa-pinned
```

See the [eight-task follow-up](../codex-followup-2026-12-01/README.md) and the [C3/C4 repeats, gear motion, and validator regression](../cswa-codex-repeats-2026-12-01/README.md).
