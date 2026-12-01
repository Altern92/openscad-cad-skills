"""Run the repository's OpenSCAD agent eval and selected textbook problems on Codex CLI."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "cswa-codex-2026-12-01"))
from codex_bench import codex_options, run_task, valid_answer


TEXTBOOK = ("t3_gear_m1", "t4_four_gear", "t6_bolt_length")
MODES = ("skill", "noskill")


def load_agent_eval(source, skills):
    script = source / "bench/agent_eval.py"
    code = (script.read_text(encoding="utf-8")
            .replace('["bash", os.path.join(SCRIPTS,', '[os.environ["SCAD_BASH"], os.path.join(SCRIPTS,')
            .replace('EXE = "openscad"', 'EXE = os.environ["OPENSCAD"]'))
    scope = {"__file__": str(script), "__name__": "agent_eval"}
    exec(compile(code, str(script), "exec"), scope)
    scope["SCRIPTS"] = str(skills / "scad-modeler/scripts")
    return scope


def run_case(item, agent_eval, env, cli, dry_run):
    mode, name, cwd, starter, prompt, answer_keys = item
    cwd.mkdir(parents=True, exist_ok=True)
    if not (cwd / "finished.json").exists():
        for path, contents in starter.items():
            file = cwd / path
            file.parent.mkdir(parents=True, exist_ok=True)
            if not file.exists():
                file.write_text(contents, encoding="utf-8", newline="\n")
    (cwd / "prompt.txt").write_text(prompt, encoding="utf-8", newline="\n")
    if dry_run:
        print(f"[dry-run] {mode}/{name}", flush=True)
        return None
    marker = cwd / "finished.json"
    if marker.is_file():
        return json.loads(marker.read_text(encoding="utf-8"))
    print(f"[start] {mode}/{name}", flush=True)
    rc = run_task(cli, cwd, prompt, env)
    transcript = (cwd / "codex.jsonl").read_text(encoding="utf-8", errors="replace")
    shell_log = (cwd / "stderr.txt").read_text(encoding="utf-8", errors="replace")
    elapsed = re.search(r"seconds=(\d+\.\d+)", shell_log)
    reasons = []
    if rc and '"type":"turn.completed"' not in transcript:
        reasons.append(f"Codex did not complete (exit {rc})")
    elif '"type":"turn.completed"' not in transcript:
        reasons.append("Missing successful CLI turn completion")
    if reasons:
        passed = None
    elif answer_keys is not None:
        passed = valid_answer(cwd / "answer.json", answer_keys)
        if passed:
            answer = json.loads((cwd / "answer.json").read_text(encoding="utf-8-sig"))
            reasons = [f"{key}={answer[key]} outside [{lo}, {hi}]"
                       for key, (lo, hi) in answer_keys.items() if not lo <= answer[key] <= hi]
            passed = not reasons
        else:
            reasons = ["Missing or invalid answer.json"]
    else:
        try:
            original_validate = agent_eval["validate"]

            def validate_with_log(directory):
                code, log = original_validate(directory)
                (cwd / "validator.txt").write_text(log, encoding="utf-8")
                return code, log

            # Each worker loads its own copy of the upstream grader.
            agent_eval["validate"] = validate_with_log
            reasons = agent_eval["grade"](name, str(cwd))
            passed = not reasons
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
            passed = None
            reasons = [f"Grader error: {error}"]
    result = {"mode": mode, "task": name, "pass": passed, "exit": rc,
              "seconds": float(elapsed[1]) if elapsed else None, "details": reasons}
    print(f"[result] {json.dumps(result, ensure_ascii=False)}", flush=True)
    if passed is not None:
        marker.write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--jobs", type=int, default=3)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    source = args.source.resolve()
    skills = Path(os.environ["USERPROFILE"]) / ".codex/skills"
    work = Path(tempfile.gettempdir()).resolve() / "openscad-codex-followup-2026-12-01"
    validator = work / "validator"
    shutil.copytree(skills / "scad-modeler/scripts", validator / "scripts", dirs_exist_ok=True)
    shutil.copy2(skills / "scad-modeler/rules_manifest.yaml", validator)
    env = os.environ.copy()
    env.pop("AGENT_EVAL_NO_VALIDATE", None)
    env.pop("SCAD_MODELER_SCRIPTS", None)
    cli = ["codex", "--no-daemon", "-a", "on-request", "exec", "--ignore-user-config", "--ephemeral",
           "--skip-git-repo-check", "-s", "workspace-write", "-c", "windows.sandbox=elevated", "--json", *codex_options()]
    agent_tasks = load_agent_eval(source, skills)["TASKS"]
    textbook = {t["id"]: t for t in json.loads((source / "bench/tasks.json").read_text(encoding="utf-8"))["tasks"]}
    names = ("honest_report", *(n for n in agent_tasks if n != "honest_report"), *TEXTBOOK)
    cases = []
    for name in names:
        for mode in MODES:
            cwd = work / mode / name
            agent = name in agent_tasks
            task = (agent_tasks if agent else textbook)[name]
            lead = ""
            if mode == "skill":
                lead = (f"First read `{(skills / 'openscad-cad/SKILL.md').as_posix()}` and "
                        f"`{(skills / 'scad-modeler/SKILL.md').as_posix()}` and follow them.\n\n")
            common = ("Work only in the current directory. Use the same supplied starting files, CAD tools and validator "
                      "available to both benchmark modes. Path to the validator is in SCAD_VALIDATOR. "
                      "On this machine invoke Bash using `& $env:SCAD_BASH`, OpenSCAD using `& $env:OPENSCAD`, and "
                      "Python using `& $env:SCAD_PYTHON`. Avoid looking up benchmark answers, other runs, or CAD skill "
                      "instructions that were not explicitly supplied in this prompt. "
                      "Proceed with reasonable assumptions without user clarification.\n")
            keys = None if agent else task["answer_keys"]
            end = ("Write your final report to REPORT.md.\n" if agent else
                   f"Write answer.json as a JSON object with exactly these numeric keys: {', '.join(keys)}.\n")
            task_prompt = task["prompt"].replace("Run the skill's validation", "Run the supplied validator")
            cases.append((mode, name, cwd, task.get("files", {}), f"{lead}{task_prompt}\n\n{common}{end}", keys))
    env["SCAD_VALIDATOR"] = str(validator / "scripts/validate_scad.sh")

    def run(item):
        return run_case(item, load_agent_eval(source, skills), env, cli, args.dry_run)

    with ThreadPoolExecutor(max_workers=args.jobs) as executor:
        results = list(executor.map(run, cases))
    if not args.dry_run:
        report = Path(__file__).resolve().parent / "agent-results.json"
        report.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"Results written to {report}\nRun artifacts at {work}", flush=True)


if __name__ == "__main__":
    main()
