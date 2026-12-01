"""Run exactly the upstream regression fixtures and GenKit concurrently on Windows."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import os
from pathlib import Path
import subprocess
import tempfile


LAUNCHER = r"""#!/usr/bin/env bash
set -uo pipefail
export SCAD_MODELER_SCRIPTS="$(cygpath -u "$1")"
export PATH="$SCAD_MODELER_SCRIPTS/bin:$PATH"
. "$SCAD_MODELER_SCRIPTS/resolve_python.sh"
cd "$(cygpath -u "$2")" || exit 4
if [ "$3" = genkit ]; then
    SCAD_GATE="$SCAD_MODELER_SCRIPTS/validate_scad.sh" bash run_all.sh
else
    bash run_test.sh
fi
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--skill", type=Path, required=True)
    parser.add_argument("--jobs", type=int, default=5)
    parser.add_argument("--only", action="append", default=[])
    parser.add_argument("--results", type=Path, default=Path(__file__).with_name("regression-results.json"))
    args = parser.parse_args()
    base = args.skill.resolve()
    root = Path(tempfile.mkdtemp(prefix="openscad-regression-workers-"))
    shim = root / "run.sh"
    shim.write_text(LAUNCHER, encoding="utf-8", newline="\n")
    env = os.environ.copy()
    env.update(OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1", MKL_NUM_THREADS="1")
    cases = [(p.name, p) for p in sorted((base / "tests/fixtures").iterdir()) if (p / "run_test.sh").is_file()]
    cases.append(("genkit", base / "tests/genkit"))
    if args.only:
        cases = [case for case in cases if case[0] in args.only]
        if len(cases) != len(set(args.only)):
            parser.error("Unknown fixture group")
    print(f"Workspace {root}, {len(cases)} fixture groups", flush=True)

    def run(case):
        name, cwd = case
        with (root / f"{name}.log").open("wb") as out:
            with subprocess.Popen([env["SCAD_BASH"], str(shim), str(base / "scripts"), str(cwd), name],
                                  env=env, stdout=out, stderr=subprocess.STDOUT) as proc:
                try:
                    code = proc.wait(timeout=30 * 60)
                except subprocess.TimeoutExpired:
                    subprocess.run(["taskkill","/F","/T","/PID",str(proc.pid)],stdout=out,stderr=out)
                    code = 124
        return name, code

    counts = {}
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        for future in as_completed(pool.submit(run, case) for case in cases):
            name, code = future.result()
            counts[name] = code
            print(f"{'PASS' if code == 0 else 'FAIL'} {name} exit={code}", flush=True)
            (root / "progress.json").write_text(json.dumps(counts, indent=2), encoding="utf-8")
    good = sum(code == 0 for code in counts.values())
    print(f"Regression groups: {good} passed, {len(counts)-good} failed/incomplete.", flush=True)
    args.results.write_text(json.dumps(counts, indent=2), encoding="utf-8")
    return int(good != len(counts))


if __name__ == "__main__":
    raise SystemExit(main())
