"""Run a staged Windows copy of the pipeline benchmark with current control declarations."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--scripts", type=Path, required=True)
    parser.add_argument("--only", action="append")
    parser.add_argument("--jobs", type=int, default=2)
    args = parser.parse_args()
    source = args.source / "bench/pipeline_bench.py"
    patched = source.read_text(encoding="utf-8").replace(
        '["bash", os.path.join(scripts,', '[os.environ["SCAD_BASH"], os.path.join(scripts,')
    patched = patched.replace("        out = r.stdout + r.stderr",
                              "        out = r.stdout + r.stderr\n        with open(os.path.join(d, \"validator.log\"), \"w\", encoding=\"utf-8\") as trace:\n            trace.write(out)")
    marker = "\n\nif __name__ == "
    addition = '''
# Compatibility with the current validator's retention and behavior declarations.
for part in ("base", "cover"):
    CLEAN[f"parts/{part}.scad"] += (
        "\\n// NO_RETENTION: Open gravity-stack fixture. The two plates are not fastened.\\n"
    )
behavior = {
    "scad": "assembly.scad",
    "bodies": {
        "base": {"render": [{"MODE": "part", "PART": "base"}], "static": True},
        "cover": {"render": [{"MODE": "part", "PART": "cover"}]},
    },
    "joints": [{"a": "base", "b": "cover", "max_gap": 0.05, "why": "Cover rests on the lower plate"}],
}
CLEAN["behavior.json"] = json.dumps(behavior)
for index, (name, category, mutate, check) in enumerate(CASES):
    if name != "ctl_no_joint_excused":
        continue
    def add_spare(files, original=mutate):
        original(files)
        files["parts/clip.scad"] = files["parts/clip.scad"].replace(
            "cube([10, 10, 2]);", "module clip() cube([10, 10, 2]);\\nclip();"
        )
        desc = copy.deepcopy(behavior)
        desc["bodies"]["clip"] = {"render": [{"MODE": "part", "PART": "clip"}], "static": True}
        files["behavior.json"] = json.dumps(desc)
        files["assembly.scad"] = files["assembly.scad"].replace(
            "use <parts/cover.scad>", "use <parts/cover.scad>\\nuse <parts/clip.scad>"
        ).replace(
            'else assert(false,', 'else if (n == "clip") translate([60,0,0]) clip();\\n    else assert(false,'
        ).replace('place("cover"); }', 'place("cover"); place("clip"); }')
    CASES[index] = (name, category, add_spare, check)
'''
    assert marker in patched
    patched = patched.replace(marker, "\n" + addition + marker, 1)
    workspace = Path(tempfile.mkdtemp(prefix="openscad-pipeline-control-"))
    stage = workspace / "pipeline_bench.py"
    stage.write_text(patched, encoding="utf-8")
    scope = {"__file__": str(stage), "__name__": "pipeline_bench"}
    exec(compile(patched, str(stage), "exec"), scope)
    cases = [(name, want) for name, _, _, want in scope["CASES"] if args.only is None or name in args.only]
    if not cases:
        raise SystemExit("No case matches --only")
    print(f"Workspace {workspace}; {len(cases)} case(s)", flush=True)
    env = os.environ.copy()
    env.update(OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1", MKL_NUM_THREADS="1")

    def run(case):
        name, want = case
        try:
            proc = subprocess.run([sys.executable, str(stage), "--scripts", str(args.scripts.resolve()),
                                   "--only", name, "--keep", str(workspace / "cases")],
                                  capture_output=True, text=True, env=env, timeout=1000)
            log = proc.stdout + proc.stderr
            row = next((line for line in log.splitlines() if re.match(r"^(ok  |MISS) ", line)), None)
            state = "PASS" if row and row.startswith("ok  ") else "FAIL" if row else "INCOMPLETE"
        except subprocess.TimeoutExpired as error:
            log = str(error)
            state, row = "INCOMPLETE", None
        (workspace / f"{name}.log").write_text(log, encoding="utf-8")
        return name, want, state, row or log.splitlines()[-1:]

    counts = dict(defects=0, caught=0, controls=0, controls_passed=0, incomplete=0)
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        futures = [pool.submit(run, case) for case in cases]
        for future in as_completed(futures):
            name, want, state, line = future.result()
            counts["incomplete"] += state == "INCOMPLETE"
            if want is None:
                counts["controls"] += 1
                counts["controls_passed"] += state == "PASS"
            else:
                counts["defects"] += 1
                counts["caught"] += state == "PASS"
            print(f"{name}: {state} {line}", flush=True)
    print(counts, flush=True)
    return 0 if all((counts["caught"] == counts["defects"], counts["controls_passed"] == counts["controls"])) else 1


if __name__ == "__main__":
    sys.exit(main())
