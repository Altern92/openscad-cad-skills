import collections
import concurrent.futures
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

VERDICT = re.compile(r"^(KILLED|SURVIVED|NOT_APPLICABLE|BASELINE_RED|CRASH)\s+(\S+) ")

def worker(skill, bash_launcher, fixture, catalog, resultdir):
    spec = importlib.util.spec_from_file_location("upstream_mutants", skill / "tests/tools/semantic_mutants.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    attempts = []
    def run_fixture(scripts, fixtures, name):
        base = Path(scripts) == skill / "scripts"
        env = dict(os.environ, SCAD_MUTANT_INNER="1")
        with tempfile.TemporaryFile() as logs:
            args = [env["SCAD_BASH"], str(bash_launcher), scripts, str(Path(fixtures) / name), name]
            proc = subprocess.Popen(args, env=env, stdout=logs, stderr=subprocess.STDOUT)
            timed_out = False
            try:
                code = proc.wait(timeout=900)
            except subprocess.TimeoutExpired:
                timed_out = True
                proc.kill()
                proc.wait(timeout=15)
                code = 124
            logs.seek(0)
            output = logs.read().decode("utf-8", "replace")
        attempts.append({"base":base, "code":code, "timeout":timed_out,
                         "diagnostics":output.splitlines()[-12:] if code!=0 else []})
        if timed_out:
            output += "\nTraceback (most recent call last): Windows fixture timeout\n"
        return code, output
    mod.run_fixture = run_fixture
    log = io.StringIO()
    error = None
    with contextlib.redirect_stdout(log):
        try:
            mod.main(str(skill / "scripts"), str(skill / "tests/fixtures"), str(catalog))
        except Exception as exc:
            error = f"{type(exc).__name__}: {exc}"
    local_log = {"raw_upstream":log.getvalue(),"attempts":attempts,"error":error}
    (resultdir / f"{fixture}.json").write_text(json.dumps(local_log, ensure_ascii=False), encoding="utf-8")
    outputs = {}
    mutation_attempts = iter(x for x in attempts if not x["base"])
    baseline = next((x for x in attempts if x["base"]),None)
    for line in log.getvalue().splitlines():
        match = VERDICT.match(line)
        if not match:
            continue
        verdict, mid = match.groups()
        attempt = next(mutation_attempts,None) if verdict in ("KILLED","SURVIVED","CRASH") else None
        if attempt and attempt["timeout"]:
            verdict = "TIMEOUT"
        elif verdict=="BASELINE_RED" and baseline and baseline["timeout"]:
            verdict = "BASELINE_TIMEOUT"
        outputs[mid] = verdict
    return {"fixture":fixture,"baseline_exit":baseline["code"] if baseline else None,
            "outputs":outputs,"worker_error":error is not None}

def controller(skill, launcher, catalog, resultdir, jobs):
    fixtures=collections.defaultdict(list)
    for line in catalog.read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.startswith("#"):
            fields=line.split("\t")
            fixtures[fields[4]].append(line)
    resultdir.mkdir(exist_ok=True)
    progress=resultdir / "progress.jsonl"
    if progress.exists():
        raise RuntimeError("Progress already exists")
    def run(fixture, lines):
        tsv=resultdir / f"{fixture}.tsv"
        tsv.write_text("\n".join(lines)+"\n", encoding="utf-8")
        args=[sys.executable, "-u", __file__, "worker", str(skill), str(launcher),
              fixture, str(tsv), str(resultdir)]
        proc=subprocess.run(args,capture_output=True,text=True,encoding="utf-8",errors="replace")
        if proc.returncode:
            (resultdir / f"{fixture}.launcher.log").write_text(proc.stdout+proc.stderr,encoding="utf-8")
            return {"fixture":fixture,"baseline_exit":None,"outputs":{},"worker_error":True}
        return json.loads(proc.stdout)
    print(f"Starting {sum(map(len,fixtures.values()))} rows in {len(fixtures)} fixture groups; workers={jobs}",flush=True)
    counts=collections.Counter()
    with progress.open("w",encoding="utf-8",buffering=1) as journal:
        with concurrent.futures.ThreadPoolExecutor(max_workers=jobs) as pool:
            futures={pool.submit(run,fixture,lines): (fixture,lines) for fixture,lines in fixtures.items()}
            for i,future in enumerate(concurrent.futures.as_completed(futures),1):
                fixture,lines=futures[future]
                try:
                    record=future.result()
                except Exception as e:
                    (resultdir / f"{fixture}.launcher.log").write_text(f"{type(e).__name__}: {e}",encoding="utf-8")
                    record={"fixture":fixture,"baseline_exit":None,"outputs":{},"worker_error":True}
                for line in lines:
                    record["outputs"].setdefault(line.split("\t",1)[0],"NOT_RUN")
                counts.update(record["outputs"].values())
                journal.write(json.dumps(record)+"\n")
                print(f"{i}/{len(fixtures)} {fixture} baseline={record['baseline_exit']} {dict(counts)}",flush=True)
    (resultdir / "complete.json").write_text(json.dumps(dict(counts)),encoding="utf-8")
    return int(any(verdict!="KILLED" for verdict in counts))

if __name__=="__main__":
    mode,skill,launcher,*rest=sys.argv[1:]
    if mode=="worker":
        fixture,catalog,resultdir=rest
        print(json.dumps(worker(Path(skill),Path(launcher),fixture,Path(catalog),Path(resultdir))))
    else:
        catalog,resultdir,jobs=rest
        sys.exit(controller(Path(skill),Path(launcher),Path(catalog),Path(resultdir),int(jobs)))
