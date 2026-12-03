#!/usr/bin/env python3
"""Replay recorded checker inputs against the Python reference or scad-check."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import venv

from common import ENV_KEYS, LOCAL_ENV, OPTIONAL_VENVS, Paths, differences, observed, restore, write_json

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
STATUSES = ("match", "mismatch", "not_ported", "env_skip", "error")


def rust_argv(mapping, argv, paths):
    if not isinstance(mapping, dict) or not mapping.get("subcommand"):
        raise ValueError("Rust mapping must be 'missing' or have a subcommand")
    subcommand = mapping["subcommand"]
    if isinstance(subcommand, str):
        subcommand = [subcommand]
    template = mapping.get("argv", ["{argv}"])
    rewritten = []
    for token in template:
        if token == "{argv}":
            rewritten.extend(argv)
        elif token.startswith("{arg:") and token.endswith("}"):
            rewritten.append(argv[int(token[5:-1])])
        else:
            rewritten.append(paths.decode(token))
    replacements = mapping.get("replace", {})
    return subcommand + [replacements.get(word, word) for word in rewritten]


def runtime_env(row, paths, source_paths):
    env = os.environ.copy()
    for key in list(env):
        if key.startswith("SCAD_PARITY_") or (
            (key.startswith("SCAD_") or key in ENV_KEYS)
            and key not in LOCAL_ENV and key not in row["env"]
        ):
            env.pop(key)
    env.pop("BASH_ENV", None)
    for key in OPTIONAL_VENVS:
        env.pop(key, None)
    if env.get("PYTHONPATH"):
        env["PYTHONPATH"] = os.pathsep.join(
            part for part in env["PYTHONPATH"].split(os.pathsep) if Path(part).resolve() != HERE)
    # Retain the drive spelling provided by tempfile. On Windows, converting
    # it to an MSYS mount or resolving the short user path can hide the scratch dir.
    work = paths.original_roots["work"]
    work.mkdir(parents=True, exist_ok=True)
    env.update(TMP=str(work), TEMP=str(work), TMPDIR=work.as_posix(), SCAD_PYTHON=sys.executable,
               HOME=str(work / "home"), XDG_CONFIG_HOME=str(work / "xdg-config"), XDG_DATA_HOME=str(work / "xdg-data"))
    receipt = work / "receipt.key"
    receipt.write_text("parity-fixture-key", encoding="ascii")
    env["SCAD_RECEIPT_KEY"] = str(receipt)
    for key, value in row["env"].items():
        if isinstance(value, str):
            env[key] = paths.decode(source_paths.encode(value))
        elif key == "OPENSCAD" and value.get("missing_executable"):
            env[key] = str(work / "missing-openscad")
        elif key == "PATH":
            captured = [paths.decode(source_paths.encode(part)) for part in value]
            env["PATH"] = os.pathsep.join([*captured, env.get("PATH", "")])
    Path(env["HOME"]).mkdir(parents=True, exist_ok=True)
    return env


def run_case(row, options, info, source_paths, rust_map):
    if options.impl == "rust":
        mapping = rust_map["checkers"].get(row["checker"], rust_map.get("default", "missing"))
        if mapping == "missing":
            return "not_ported", []
    missing = [key for key in row.get("optional_venvs", []) if key not in options.solver_venvs]
    if missing:
        return "env_skip", [f"{key} was available when recorded; provide the corresponding replay venv" for key in missing]
    with tempfile.TemporaryDirectory(prefix="scad-parity-replay-") as directory:
        sandbox = Path(directory)
        repo = sandbox / "repo"
        shutil.copytree(options.repo, repo, ignore=shutil.ignore_patterns(
            ".git", "parity", "__pycache__", ".venv", "build", "node_modules", "bench", "tests"
        ))
        paths = Paths({"repo": repo, "work": sandbox / "work", **options.library_roots})
        env = runtime_env(row, paths, source_paths)
        for key in row.get("optional_venvs", []):
            env[key] = options.solver_venvs[key]
        for directory in row.get("directories", []):
            paths.target(directory).mkdir(parents=True, exist_ok=True)
        for name, entry in row["inputs"].items():
            restore(options.corpus / "corpus", entry, paths.target(name), source_paths, paths)
        for name in row.get("fixture_venvs", []):
            venv.EnvBuilder(with_pip=False).create(paths.target(name))
        cwd = paths.target(row["cwd"])
        cwd.mkdir(parents=True, exist_ok=True)
        args = [paths.decode(source_paths.encode(arg)) for arg in row["argv"]]
        if options.impl == "rust":
            cmd = [options.rust_bin, *rust_argv(mapping, args, paths)]
        else:
            interpreter = options.bash if row["interpreter"] == "bash" else (
                paths.decode(row["python"]) if row.get("python") else sys.executable)
            script = str(paths.target(row["script"]))
            cmd = [interpreter, script, *args]
            if row.get("behavior_cache"):
                metadata = sandbox / "cache.json"
                write_json(metadata, {"roots": {name: str(path) for name, path in paths.original_roots.items()},
                                      "files": row["behavior_cache"]})
                cmd = [interpreter, str(HERE / "behavior_cache.py"), "replay", str(metadata), script, *args]
        proc = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, timeout=options.timeout)
        observations = {"exit_code": proc.returncode, **observed(proc.stdout, proc.stderr, paths)}
        failures = differences(row, observations)
        return ("mismatch" if failures else "match"), failures


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--impl", choices=("python", "rust"), required=True)
    parser.add_argument("--map", type=Path, default=HERE / "rust_map.json")
    parser.add_argument("--corpus", type=Path, default=HERE / ("corpus-windows" if os.name == "nt" else "corpus-linux"))
    parser.add_argument("--records", type=Path, help="Override the JSONL records without changing the blobs.")
    parser.add_argument("--repo", type=Path, default=REPO)
    parser.add_argument("--report", type=Path, default=HERE / "report.json")
    parser.add_argument("--bash", default=os.environ.get("SCAD_BASH", "bash"))
    parser.add_argument("--rust-bin", default="scad-check")
    parser.add_argument("--fea-venv", type=Path, default=os.environ.get("SCAD_FEA_VENV"))
    parser.add_argument("--step-venv", type=Path, default=os.environ.get("SCAD_STEP_VENV"))
    parser.add_argument("--timeout", type=int, default=1800)
    parser.add_argument("--jobs", type=int, default=1)
    args = parser.parse_args()
    args.solver_venvs = {
        key: str(path.resolve()) for key, path in
        (("SCAD_FEA_VENV", args.fea_venv), ("SCAD_STEP_VENV", args.step_venv))
        if path and (path / "bin/python").is_file()
    }
    args.corpus = args.corpus.resolve()
    info = json.loads((args.corpus / "env.json").read_text(encoding="utf-8"))
    rust_map = json.loads(args.map.read_text(encoding="utf-8"))
    source_paths = Paths(info["path_origins"], info["path_aliases"])
    records = args.records or args.corpus / "records.jsonl"
    counts = defaultdict(Counter)
    details = []
    with tempfile.TemporaryDirectory(prefix="scad-parity-libs-") as directory:
        args.library_roots = {name: Path(directory) / name for name in info["path_origins"] if name.startswith("lib")}
        library_paths = Paths({"repo": args.repo, "work": Path(directory) / "work", **args.library_roots})
        if args.impl == "python" or any(value != "missing" for value in rust_map["checkers"].values()):
            for name, entry in info.get("libraries", {}).items():
                restore(args.corpus / "corpus", entry, library_paths.target(name), source_paths, library_paths)
        def evaluate(row):
            try:
                status, messages = run_case(row, args, info, source_paths, rust_map)
            except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
                status, messages = "error", [f"{type(exc).__name__}: {exc}"]
            return row, status, messages

        with records.open(encoding="utf-8") as source, ThreadPoolExecutor(max_workers=args.jobs) as pool:
            rows = (json.loads(line) for line in source if line.strip())
            for row, status, messages in pool.map(evaluate, rows):
                counts[row["checker"]][status] += 1
                if status in ("mismatch", "env_skip", "error"):
                    details.append({"id": row["id"], "checker": row["checker"], "status": status, "details": messages})
    totals = sum(counts.values(), Counter())
    report = {
        "implementation": args.impl,
        "totals": {status: totals[status] for status in STATUSES},
        "checkers": {checker: {status: tally[status] for status in STATUSES}
                     for checker, tally in sorted(counts.items())},
        "differences": details,
    }
    args.report.parent.mkdir(parents=True, exist_ok=True)
    write_json(args.report, report)
    print(f"{'checker':36} {'match':>8} {'mismatch':>8} {'not_ported':>10} {'ENV-SKIP':>8} {'error':>8}")
    for checker, tally in [*sorted(counts.items()), ("TOTAL", totals)]:
        print(f"{checker:36} {tally['match']:8} {tally['mismatch']:8} {tally['not_ported']:10} {tally['env_skip']:8} {tally['error']:8}")
    return int(not counts or bool(totals["mismatch"] or totals["env_skip"] or totals["error"]))


if __name__ == "__main__":
    sys.exit(main())
