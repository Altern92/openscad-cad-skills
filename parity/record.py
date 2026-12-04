#!/usr/bin/env python3
"""Run the Python suite with transparent Python and Bash invocation hooks."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import time
import uuid

from common import ENV_KEYS, LOCAL_ENV, OPTIONAL_VENVS, Paths, file_entry, files_under, observed, write_json

SESSION = "SCAD_PARITY_SESSION"
HERE = Path(__file__).resolve().parent
REPO = HERE.parent


def executable(value):
    resolved = shutil.which(value) or (value if Path(value).is_file() else None)
    if not resolved:
        raise ValueError(f"Executable not found: {value}")
    return str(Path(resolved).resolve())


def shell_path(bash, path):
    if os.name == "nt":
        return subprocess.check_output(
            [bash, "-c", 'cygpath -ua "$1"', "parity", str(path)], text=True
        ).strip()
    return str(path)


def windows_aliases(bash, path):
    native = Path(os.path.realpath(path))
    short, msys = subprocess.check_output(
        [bash, "-c", 'cygpath -ams "$1"; cygpath -ua "$1"', "parity", str(path)], text=True,
    ).splitlines()
    native_parts, short_parts = native.parts, Path(short).parts
    aliases = [msys, short, native.as_posix()]
    if len(native_parts) == len(short_parts):
        for i in range(1, len(native_parts)):
            aliases.append(Path(*short_parts[:i], *native_parts[i:]).as_posix())
            aliases.append(Path(*native_parts[:i], *short_parts[i:]).as_posix())
    return sorted(set(aliases))


def command_path(token, paths, cwd):
    value = token.split("=", 1)[1] if token.startswith("-") and "=" in token else token
    if not value or value.startswith("-"):
        return None
    candidate = Path(paths.decode(paths.encode(value)))
    return candidate if candidate.is_absolute() else cwd / candidate


SCAD_REFERENCE = re.compile(
    rb'(?:\b(?:include|use)\s*<([^>]+)>|\b(?:import|surface)\s*\(\s*(?:file\s*=\s*)?"([^"]+)")'
)


def inputs(cwd, argv, script, paths, store, environment, solver_fixtures):
    candidates = []
    if paths.relative(cwd) not in (None, "repo", "work"):
        candidates.append(cwd)
    candidates += [p for item in argv if (p := command_path(item, paths, cwd)) is not None]
    candidates += [script, script.parent.parent if (paths.relative(script) or "").startswith("work/") else script]
    for key, value in environment.items():
        values = value if key == "PATH" else [value]
        for item in values:
            if isinstance(item, str) and item.startswith("@/work/"):
                # The activated interpreter is captured as a recipe for a fixture venv.
                if key not in {"SCAD_PYTHON", *OPTIONAL_VENVS}:
                    candidates.append(Path(paths.decode(item)))
    candidates.extend(solver_fixtures)
    snapshot = {}
    directories = set()
    seen = set()
    for location in candidates:
        location = location.resolve()
        if location in seen:
            continue
        seen.add(location)
        relative = paths.relative(location)
        if relative is None or relative in ("repo", "work"):
            continue
        for path in files_under(location, directories):
            name = paths.relative(path)
            if name is None or name in snapshot:
                continue
            try:
                snapshot[name] = file_entry(path, store)
                if path.suffix.lower() == ".scad":
                    for groups in SCAD_REFERENCE.findall(path.read_bytes()):
                        child = next(value for value in groups if value).decode("utf-8", errors="replace")
                        dependency = command_path(child, paths, path.parent)
                        if dependency is not None and (paths.relative(dependency) or "").startswith(("repo/", "work/")):
                            candidates.append(dependency)
            except FileNotFoundError:
                # A nested concurrent render can replace its file between discovery and read.
                if path.exists():
                    raise
    return snapshot, sorted(name for directory in directories if (name := paths.relative(directory)))


def current_env(paths):
    snapshot = {}
    for key, value in os.environ.items():
        if key.startswith("SCAD_PARITY_") or not (key.startswith("SCAD_") or key in ENV_KEYS):
            continue
        if any(word in key for word in ("SECRET", "TOKEN", "PASSWORD")):
            snapshot[key] = {"local": True}
            continue
        relative = paths.encode(value)
        if key in LOCAL_ENV and relative == value:
            snapshot[key] = {"local": True}
        elif key == "OPENSCAD" and relative == value and Path(value).is_absolute():
            snapshot[key] = {"local": True} if Path(value).is_file() else {"missing_executable": True}
        elif key == "HOME" and relative == value:
            snapshot[key] = {"local": True}
        else:
            snapshot[key] = relative
    # Preserve fixture-specific executable shims but keep the host's runtime paths portable.
    entries = os.environ.get("PATH", "").split(os.pathsep)
    snapshot["PATH"] = [part for value in entries if (part := paths.encode(value)).startswith("@/")]
    return snapshot


def solver_environments(script, paths, cwd, environment):
    external = []
    fixtures = []
    for key, (default, checkers) in OPTIONAL_VENVS.items():
        if script.name not in checkers:
            continue
        value = os.environ.get(key) or str(Path.home() / ".local/share/scad-modeler" / default)
        root = command_path(value, paths, cwd)
        if not (root / "bin/python").is_file():
            continue  # Preserve deliberately missing fixture venvs and their checker exit codes.
        relative = paths.relative(root)
        if relative and not (root / "pyvenv.cfg").is_file():
            # Fixture shell launchers use inputs adjacent to the venv (table.json, stub.py, rc).
            fixtures.extend([root, root.parent])
            environment[key] = "@/" + relative
        else:
            external.append(key)
            environment[key] = {"local": True}
    return external, fixtures


def capture(kind, argv):
    config = json.loads(Path(os.environ[SESSION]).read_text(encoding="utf-8"))
    paths = Paths(config["roots"], config["aliases"])
    cwd = Path.cwd().resolve()
    script = Path(argv[0]).resolve()
    project = paths.relative(cwd)
    source = paths.relative(script)
    if project is None or source is None:
        raise ValueError(f"Invocation escaped isolated parity roots: {script.name}")
    output = Path(config["output"])
    started = time.time_ns()
    environment = current_env(paths)
    fixture_venvs = set()
    for interpreter in (sys.executable, os.environ.get("SCAD_PYTHON")):
        if not interpreter:
            continue
        candidate = command_path(interpreter, paths, cwd)
        if candidate is None:
            continue
        root = candidate.parent.parent
        name = paths.relative(root)
        if name and name.startswith("work/") and (root / "pyvenv.cfg").is_file():
            fixture_venvs.add(name)
    optional_venvs, solver_fixtures = solver_environments(script, paths, cwd, environment)
    snapshot, directories = inputs(cwd, argv[1:], script, paths, output / "corpus", environment, solver_fixtures)
    py_path = paths.encode(sys.executable) if kind == "python" else None
    env = os.environ.copy()
    env["SCAD_PARITY_SKIP_" + kind.upper()] = "1"
    interpreter = sys.executable if kind == "python" else config["bash"]
    cache = [name for name in snapshot if "/build/behavior/" in name] if script.name == "check_behavior.py" else []
    if cache:
        with tempfile.TemporaryDirectory(dir=output) as temp:
            metadata = Path(temp) / "cache.json"
            write_json(metadata, {"roots": config["roots"], "aliases": config["aliases"], "files": cache})
            proc = subprocess.run([interpreter, str(HERE / "behavior_cache.py"), "record", str(metadata),
                                   str(script), *argv[1:]], env=env, capture_output=True)
            behavior_cache = json.loads(metadata.read_text(encoding="utf-8"))
    else:
        proc = subprocess.run([interpreter, *argv], env=env, capture_output=True)
        behavior_cache = {}
    row = {
        "id": f"{started}-{uuid.uuid4().hex[:8]}",
        "checker": script.name,
        "script": source,
        "interpreter": kind,
        "argv": [paths.encode(arg) for arg in argv[1:]],
        "cwd": project,
        "env": environment,
        "fixture_venvs": sorted(fixture_venvs),
        "optional_venvs": optional_venvs,
        "python": py_path if py_path and py_path.startswith("@/") else None,
        "inputs": snapshot,
        "directories": directories,
        "behavior_cache": behavior_cache,
        "exit_code": proc.returncode,
        **observed(proc.stdout, proc.stderr, paths),
    }
    write_json(output / "events" / (row["id"] + ".json"), row)
    sys.stdout.buffer.write(proc.stdout)
    sys.stderr.buffer.write(proc.stderr)
    sys.stdout.flush()
    sys.stderr.flush()
    return proc.returncode


def version(program):
    run = subprocess.run([program, "--version"], capture_output=True, text=True, timeout=30)
    return (run.stdout + run.stderr).strip().splitlines()[0] if run.stdout or run.stderr else "unknown"


def run_suite(args):
    import trimesh

    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    if any(output.iterdir()):
        raise ValueError(f"Recording output must start empty: {output}")
    (output / "corpus").mkdir()
    (output / "events").mkdir()
    bash = executable(args.bash)
    openscad = executable(os.environ.get("OPENSCAD", "openscad"))
    with tempfile.TemporaryDirectory(prefix="scad-parity-record-") as directory:
        sandbox = Path(directory)
        repo = sandbox / "repo"
        work = sandbox / "work"
        work.mkdir()
        shutil.copytree(args.repo, repo, ignore=shutil.ignore_patterns(
            ".git", "parity", "__pycache__", ".venv", "build", "node_modules"
        ))
        libs = [Path(p).resolve() for p in os.environ.get("OPENSCADPATH", "").split(os.pathsep) if Path(p).is_dir() and p]
        roots = {"repo": str(repo), "work": str(work), **{f"lib{i}": str(p) for i, p in enumerate(libs)}}
        aliases = ({key: windows_aliases(bash, value) for key, value in roots.items()}
                   if os.name == "nt" else {})
        paths = Paths(roots, aliases)
        global_inputs = {}
        for lib in libs:
            for path in files_under(lib):
                rel = paths.relative(path)
                global_inputs[rel] = file_entry(path, output / "corpus")
        source = args.repo.resolve()
        f = subprocess.run(["git", "-C", str(source), "rev-parse", "HEAD"], capture_output=True, text=True)
        scripts = repo / "scad-modeler" / "scripts"
        checkers = sorted({p.name for p in scripts.glob("check_*.py")} | {"acceptance.py", "motion_sweep.py"})
        config = sandbox / "session.json"
        write_json(config, {"roots": roots, "aliases": aliases, "bash": bash, "output": str(output), "checkers": checkers})
        env = os.environ.copy()
        env.update({
            SESSION: str(config),
            "SCAD_PARITY_PYTHON": sys.executable,
            "SCAD_PARITY_RECORDER": str(Path(__file__).resolve()),
            "SCAD_PARITY_SHELL_HOOK": shell_path(bash, HERE / "bash_hook.sh"),
            "BASH_ENV": shell_path(bash, HERE / "bash_hook.sh"),
            "PYTHONPATH": os.pathsep.join(filter(None, (str(HERE), env.get("PYTHONPATH")))),
            "SCAD_PYTHON": sys.executable,
            "OPENSCAD": openscad,
            "PYTHONUTF8": "1",
            "PYTHONIOENCODING": "utf-8",
            "HOME": str(work / "home"),
            "XDG_DATA_HOME": str(work / "xdg-data"),
            "XDG_CONFIG_HOME": str(work / "xdg-config"),
            "TMP": str(work),
            "TEMP": str(work),
            "TMPDIR": work.as_posix(),
        })
        # A synthetic key isolates fixtures that sign receipts from machine-local credentials.
        receipt = work / "receipt.key"
        receipt.write_text("parity-fixture-key", encoding="ascii")
        env["SCAD_RECEIPT_KEY"] = str(receipt)
        globals_path = output / "env.json"
        info = {
            "platform": platform.platform(),
            "openscad": version(openscad),
            "backend": env.get("BACKEND", "Manifold"),
            "python": platform.python_version(),
            "trimesh": trimesh.__version__,
            "source_revision": f.stdout.strip() if f.returncode == 0 else None,
            "path_origins": roots,
            "path_aliases": aliases,
            "libraries": global_inputs,
        }
        write_json(globals_path, info)
        suite = repo / args.suite
        with (output / "suite.log").open("wb") as log:
            code = subprocess.run([bash, str(suite)], env=env, cwd=repo, stdout=log, stderr=subprocess.STDOUT).returncode
        events = sorted((output / "events").glob("*.json"))
        counts = {}
        with (output / "records.jsonl").open("w", encoding="utf-8", newline="\n") as out:
            for event in events:
                row = json.loads(event.read_text(encoding="utf-8"))
                counts[row["checker"]] = counts.get(row["checker"], 0) + 1
                out.write(json.dumps(row, ensure_ascii=False) + "\n")
        manifests = sorted((output / "corpus").iterdir())
        info["suite_exit_code"] = code
        info["invocations"] = len(events)
        info["checkers"] = counts
        info["corpus_bytes"] = sum(p.stat().st_size for p in manifests)
        write_json(output / "manifest.json", {
            "source_revision": info["source_revision"],
            "records": hashlib.sha256((output / "records.jsonl").read_bytes()).hexdigest(),
            "bytes": info["corpus_bytes"],
            "blobs": {p.name: p.stat().st_size for p in manifests},
        })
        if (output / "errors.log").exists():
            info["capture_errors"] = (output / "errors.log").read_text(encoding="utf-8", errors="replace").count("\n")
        else:
            info["capture_errors"] = 0
        write_json(globals_path, info)
        shutil.rmtree(output / "events")
        print(json.dumps({key: info[key] for key in ("suite_exit_code", "invocations", "checkers", "corpus_bytes", "capture_errors")}))
        return 0 if events and not info["capture_errors"] else 1


def hook_error(exc):
    config = json.loads(Path(os.environ[SESSION]).read_text(encoding="utf-8"))
    with (Path(config["output"]) / "errors.log").open("a", encoding="utf-8") as log:
        log.write(f"{type(exc).__name__}: {exc}\n")
    print(f"Parity capture failed: {exc}", file=sys.stderr)


def main():
    if len(sys.argv) > 2 and sys.argv[1] == "_shell":
        try:
            return capture("bash", sys.argv[2:])
        except Exception as exc:
            hook_error(exc)
            return 125
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=REPO)
    parser.add_argument("--output", type=Path, default=HERE / ("corpus-windows" if os.name == "nt" else "corpus-linux"))
    parser.add_argument("--bash", default=os.environ.get("SCAD_BASH", "bash"))
    parser.add_argument("--suite", default="scad-modeler/tests/run_all.sh")
    return run_suite(parser.parse_args())


if __name__ == "__main__":
    sys.exit(main())
