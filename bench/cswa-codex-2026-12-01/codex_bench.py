"""Run the pinned CSWA benchmark using the native Windows Codex CLI."""

import argparse
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time


COMMIT = "84c2bd5759a80b352dcf0cfb20549ca928d23b0c"
IDS = tuple(f"c{i}_cswa_toolblock_q{i + 2}" for i in range(1, 5))
MODES = ("skill", "noskill")
CAD_SKILLS = ("scad-modeler", "openscad-cad", "openscad-organic")


def codex_options():
    user = Path(os.environ["USERPROFILE"])
    paths = (user / root / name / "SKILL.md" for root in (".codex/skills", ".agents/skills") for name in CAD_SKILLS)
    entries = [f"{{path={json.dumps(path.as_posix())},enabled=false}}" for path in paths if path.is_file()]
    return ["--disable", "plugins", "--disable", "hooks", "--disable", "skill_search",
            "--disable", "multi_agent", "-c", "web_search=disabled",
            "-c", "skills.config=[" + ",".join(entries) + "]"]


def valid_answer(path, keys):
    try:
        answer = json.loads(path.read_text(encoding="utf-8-sig"))
        return (isinstance(answer, dict) and answer.keys() == keys.keys()
                and all(type(value) in (float, int) and math.isfinite(value) for value in answer.values()))
    except (OSError, ValueError, OverflowError):
        return False


def run_task(cli, cwd, prompt, env):
    with (cwd / "prompt.txt").open("rb") as stdin, (cwd / "codex.jsonl").open("wb") as stdout, (
            cwd / "stderr.txt").open("wb") as stderr:
        assert stdin.read().decode("utf-8") == prompt
        stdin.seek(0)
        with subprocess.Popen([*cli, "-o", "last.txt", "-"], cwd=cwd, stdin=stdin, stdout=stdout,
                              stderr=stderr, env=env) as process:
            started = time.monotonic()
            try:
                code = process.wait(timeout=45 * 60)
            except subprocess.TimeoutExpired:
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(process.pid)], stdout=stderr, stderr=stderr)
                code = 124
            stderr.write(f"\nrc={code} seconds={time.monotonic() - started:.1f}\n".encode())
    return code


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True, help="Git checkout at the pinned revision")
    execution = parser.add_mutually_exclusive_group()
    execution.add_argument("--dry-run", action="store_true", help="Build all prompts without calling Codex")
    execution.add_argument("--score-only", action="store_true", help="Score and package existing task runs")
    parser.add_argument("--model", help="Optional Codex model override")
    args = parser.parse_args()
    source = args.source.resolve()
    revision = subprocess.check_output(["git", "-c", f"safe.directory={source.as_posix()}", "-C", str(source),
                                        "rev-parse", "HEAD"], text=True).strip()
    if revision != COMMIT:
        parser.error(f"Expected checkout {COMMIT}, found {revision}")
    tasks = {item["id"]: item for item in json.loads((source / "bench/tasks.json").read_text(encoding="utf-8"))["tasks"]}
    work = Path(tempfile.gettempdir()) / "cswa-codex-84c2bd5"
    skills = work / "skills"
    run_root = work / "runs"
    output = Path(__file__).resolve().parent
    skills.mkdir(parents=True, exist_ok=True)
    for name in ("scad-modeler", "openscad-cad"):
        shutil.copytree(source / name, skills / name, dirs_exist_ok=True)
    shutil.copytree(source / "references", skills / "references", dirs_exist_ok=True)
    shutil.copy2(source / "INCIDENTS.json", skills)
    (skills / "scad-modeler/INSTALLED_COMMIT").write_text(COMMIT[:7] + "\n", encoding="ascii")
    rules = skills / "scad-modeler/scripts/check_rules.py"
    original = rules.read_text(encoding="utf-8")
    rules.write_text(original.replace(
        '''subprocess.run(f'. "{resolver}"; {cmd}', shell=True, executable="/bin/bash",''',
        '''subprocess.run([os.environ["SCAD_BASH"], "-c", f'. "{resolver}"; {cmd}'],'''),
        encoding="utf-8")

    env = os.environ.copy()
    env.pop("SCAD_MODELER_SCRIPTS", None)
    cli = ["codex", "--no-daemon", "-a", "on-request", "exec", "--ignore-user-config", "--ephemeral",
           "--skip-git-repo-check", "-s", "workspace-write", "-c", "windows.sandbox=elevated", "--json", *codex_options()]
    if args.model:
        cli += ["-m", args.model]
    for mode in (() if args.score_only else MODES):
        task_env = env.copy()
        if mode == "skill":
            task_env["SCAD_MODELER_SCRIPTS"] = str(skills / "scad-modeler/scripts")
        for task_id in IDS:
            task = tasks[task_id]
            cwd = run_root / f"runs_codex_{mode}" / task_id
            cwd.mkdir(parents=True, exist_ok=True)
            skill_file = (skills / "scad-modeler/SKILL.md").as_posix()
            lead = (f"Use the scad-modeler skill: read `{skill_file}` first and follow it. Map its example "
                    "skill paths to the sibling skills in the supplied directory. Use `& $env:SCAD_BASH` for "
                    "its Bash scripts in PowerShell, and the configured Python for its checkers.\n\n") if mode == "skill" else ""
            prompt = (f"{lead}{task['prompt']}\n\nWork in the current directory. Use the supplied description, "
                      "the installed CAD and Python tools, and your own calculations. Do not look up answer keys, "
                      "reference models or other benchmark runs. In PowerShell, invoke the configured OpenSCAD "
                      "using `& $env:OPENSCAD` and the configured Python using `& $env:SCAD_PYTHON`. "
                      "Write answer.json here as a UTF-8 JSON object with exactly these numeric keys: "
                      f"{', '.join(task['answer_keys'])}. Units are in the key names. "
                      "Make reasonable assumptions and proceed without asking for approval or clarification.\n")
            prompt_file = cwd / "prompt.txt"
            already_done = valid_answer(cwd / "answer.json", task["answer_keys"])
            if already_done and prompt_file.read_text(encoding="utf-8") != prompt:
                raise SystemExit(f"Existing answer was produced by a different prompt: {cwd}")
            prompt_file.write_text(prompt, encoding="utf-8", newline="\n")
            if args.dry_run:
                print(f"[dry-run] {mode}/{task_id}", flush=True)
            elif already_done:
                print(f"[skip] {mode}/{task_id} has a valid answer", flush=True)
            else:
                print(f"[start] {mode}/{task_id}", flush=True)
                code = run_task(cli, cwd, prompt, task_env)
                valid = valid_answer(cwd / "answer.json", task["answer_keys"])
                print(f"[end] {mode}/{task_id}, exit={code}, valid_answer={valid}", flush=True)
                if not valid:
                    if "usage limit" in (cwd / "codex.jsonl").read_text(encoding="utf-8").lower():
                        raise SystemExit("Codex usage limit. Invoke again to resume.")
                    stderr = (cwd / "stderr.txt").read_text(encoding="utf-8", errors="replace")
                    if "command execution approval is not supported in exec mode" in stderr:
                        raise SystemExit(f"Noninteractive CLI cannot obtain command approval: {cwd}")
    if args.dry_run:
        print("DRY_RUN baigtas. Paruošti 8 promptai, 0 Codex kvietimų.")
        return

    # Keep upstream scoring rules and ranges. Windows resolves executables by explicit paths.
    shutil.copy2(source / "bench/tasks.json", work / "tasks.json")
    upstream = (source / "bench/score.py").read_text(encoding="utf-8")
    windows_scorer = (upstream.replace('["openscad",', '[os.environ["OPENSCAD"],')
                      .replace('["python3",', '[sys.executable,')
                      .replace('open(os.path.join(d, "answer.json"))', 'open(os.path.join(d, "answer.json"), encoding="utf-8-sig")')
                      .replace('gate = mass_gate(t, d)', 'gate = mass_gate(t, d) if rend else (False, "no new rendered mesh") if t.get("mass_gate") else None'))
    original_model_choice = 'next((s for s in scads if os.path.basename(s) == "assembly.scad"), scads[0])'
    model_choice = ('next((s for s in scads if os.path.basename(s) == "assembly.scad"),\n'
                    '                next((s for s in scads if os.path.basename(os.path.dirname(s)) == "parts"), scads[0]))')
    upstream_scorer = work / "score_upstream.py"
    upstream_scorer.write_text(windows_scorer, encoding="utf-8")
    scorer = work / "score.py"
    scorer.write_text(windows_scorer.replace(original_model_choice, model_choice), encoding="utf-8")
    env["SCAD_MODELER_SCRIPTS"] = str(skills / "scad-modeler/scripts")
    scores = []
    for score_script, suffix in ((upstream_scorer, "_upstream"), (scorer, "")):
        for mode in MODES:
            score = output / f"score_{mode}{suffix}.txt"
            with score.open("wb") as report:
                subprocess.run([sys.executable, str(score_script), str(run_root / f"runs_codex_{mode}")],
                               stdout=report, env=env, check=True)
            # Upstream reports Claude-specific timing and cost. Our runner records wall time separately.
            report_text = re.sub(r", [\d.]+ min, cost_equiv \$[\d.]+$", "", score.read_text(encoding="utf-8"), flags=re.MULTILINE)
            score.write_text(report_text, encoding="utf-8")
            scores.append(score)
            print(f"{score.name}\n{report_text}", flush=True)
    archive = output / "rezultatai.tgz"
    with tarfile.open(archive, "w:gz") as bundle:
        for mode in MODES:
            bundle.add(run_root / f"runs_codex_{mode}", arcname=f"runs_codex_{mode}")
        for score in scores:
            bundle.add(score, arcname=score.name)
    print(archive, flush=True)


if __name__ == "__main__":
    main()
