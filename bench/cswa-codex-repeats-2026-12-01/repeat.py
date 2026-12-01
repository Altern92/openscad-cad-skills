"""Repeat isolated CSWA C3 and C4 trials with the original benchmark prompts."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

import trimesh

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "cswa-codex-2026-12-01"))
from codex_bench import codex_options, run_task, valid_answer


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    temp = Path(tempfile.gettempdir()).resolve()
    base = temp / "cswa-codex-84c2bd5"
    run_root = temp / "cswa-codex-repeats-2026-12-01"
    tasks = json.loads((args.source / "bench/tasks.json").read_text(encoding="utf-8"))["tasks"]
    tasks = [task for task in tasks if task["id"] in {"c3_cswa_toolblock_q5", "c4_cswa_toolblock_q6"}]
    assert len(tasks) == 2
    cases = [(repeat, task, mode) for repeat in range(1, 4) for task in tasks for mode in ("skill", "noskill")]
    env = os.environ.copy()
    env.update(OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1", MKL_NUM_THREADS="1")
    cli = ["codex", "--no-daemon", "-a", "on-request", "exec", "--ignore-user-config", "--ephemeral",
           "--skip-git-repo-check", "-s", "workspace-write", "-c", "windows.sandbox=elevated", "--json", *codex_options()]

    def run(case):
        replicate, task, mode = case
        name = task["id"]
        current = run_root / f"r{replicate}" / mode / name
        current.mkdir(parents=True, exist_ok=True)
        prompt = (base / "runs" / f"runs_codex_{mode}" / name / "prompt.txt").read_text(encoding="utf-8")
        (current / "prompt.txt").write_text(prompt, encoding="utf-8", newline="\n")
        row = dict(replicate=replicate, task=name, mode=mode)
        if args.dry_run:
            print(f"[dry-run] {replicate}/{mode}/{name}", flush=True)
            return row
        marker = current / "result.json"
        if marker.is_file():
            return json.loads(marker.read_text(encoding="utf-8"))
        local_env = env.copy()
        local_env.pop("SCAD_MODELER_SCRIPTS", None)
        if mode == "skill":
            local_env["SCAD_MODELER_SCRIPTS"] = str(base / "skills/scad-modeler/scripts")
        print(f"[start] {replicate}/{mode}/{name}", flush=True)
        row["exit"] = run_task(cli, current, prompt, local_env)
        events = (current / "codex.jsonl").read_text(encoding="utf-8", errors="replace")
        row["completed"] = '"type":"turn.completed"' in events
        diagnostic = (current / "stderr.txt").read_text(encoding="utf-8", errors="replace")
        elapsed = re.search(r"seconds=(\d+\.\d+)", diagnostic)
        row["seconds"] = float(elapsed[1]) if elapsed else None
        answer = current / "answer.json"
        row["reported_mass_g"] = (json.loads(answer.read_text(encoding="utf-8-sig"))["mass_g"]
                                   if valid_answer(answer, task["answer_keys"]) else None)
        scads = sorted(current.rglob("*.scad"))
        main_scad = next((p for p in scads if p.name == "assembly.scad"), None)
        main_scad = main_scad or next((p for p in scads if p.parent.name == "parts"), None)
        main_scad = main_scad or next(iter(scads), None)
        row["scored_model"] = main_scad.relative_to(current).as_posix() if main_scad else None
        row["mesh_mass_g"] = None
        if main_scad and row["completed"]:
            stl = current / "_score.stl"
            stl.unlink(missing_ok=True)
            with (current / "render.txt").open("wb") as log:
                try:
                    code = subprocess.run([env["OPENSCAD"], "-o", str(stl), "--export-format", "binstl", str(main_scad)],
                                          env=env, stdout=log, stderr=subprocess.STDOUT, timeout=600).returncode
                    if not code and stl.is_file():
                        mesh = trimesh.load(str(stl), force="mesh")
                        row["mesh_mass_g"] = float(mesh.volume) * task["mass_gate"]["density_g_cm3"] / 1000
                except (OSError, ValueError, subprocess.SubprocessError) as error:
                    row["render_error"] = str(error)
        lo, hi = task["answer_keys"]["mass_g"]
        gate = task["mass_gate"]
        reported, measured = row["reported_mass_g"], row["mesh_mass_g"]
        row["answer_pass"] = reported is not None and lo <= reported <= hi
        row["mesh_pass"] = measured is not None and abs(measured - gate["mass_g"]) <= gate["mass_g"] * gate["tol_pct"] / 100
        row["points"] = (int(row["answer_pass"]) + int(row["mesh_pass"])) if row["completed"] else None
        if row["completed"]:
            marker.write_text(json.dumps(row, indent=2), encoding="utf-8")
        print(f"[result] {json.dumps(row)}", flush=True)
        return row

    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        rows = list(pool.map(run, cases))
    if not args.dry_run:
        path = Path(__file__).with_name("results.json")
        path.write_text(json.dumps(rows, indent=2), encoding="utf-8")
        print(f"Results: {path}\nRuns: {run_root}", flush=True)


if __name__ == "__main__":
    main()
