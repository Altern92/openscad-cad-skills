"""Reproduce the measurements used in the OpenSCAD reproducibility audit."""
import argparse
from collections import Counter
import hashlib
import importlib.metadata
import importlib.util
import io
import json
import math
import os
from pathlib import Path
import re
import statistics
import subprocess
import sys
import tarfile
import tempfile

import numpy as np
from shapely.geometry import Point, Polygon
import trimesh


def get_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def trace_metrics(archive_path, prefix):
    with tarfile.open(archive_path) as archive:
        events = [json.loads(line) for line in archive.extractfile(prefix + "/codex.jsonl")
                  if line.strip()]
    commands = [event["item"] for event in events
                if event.get("type") == "item.completed" and event.get("item", {}).get("type") == "command_execution"]
    start_items = [event["item"] for event in events
                   if event.get("type") == "item.started" and event.get("item", {}).get("type") == "command_execution"]
    counts = Counter()
    for item in start_items:
        command = item.get("command", "")
        for name in ("validate_scad.sh", "check_rules.py", "incidents.py"):
            counts[name] += name in command
    usage = [event.get("usage", {}) for event in events if event.get("type") == "turn.completed"]
    return dict(commands=len(commands), failed_commands=sum(i.get("status") == "failed" for i in commands),
                command_mentions=dict(counts), usage=usage[-1] if usage else {})


def published_counts(repeats):
    rounds = get_json(repeats / "results.json")
    for row in rounds:
        prefix = f'runs/r{row["replicate"]}/{row["mode"]}/{row["task"]}'
        row.update(trace_metrics(repeats / "cswa-repetitions.tgz", prefix))
    summary = {}
    for mode in ("skill", "noskill"):
        cells = [row for row in rounds if row["mode"] == mode]
        summary[mode] = dict(passes=sum(r["points"] == 2 for r in cells),
                             median_sec=statistics.median(r["seconds"] for r in cells),
                             median_commands=statistics.median(r["commands"] for r in cells),
                             median_failed_commands=statistics.median(r["failed_commands"] for r in cells),
                             sum_command_mentions={key: sum(r["command_mentions"].get(key, 0) for r in cells)
                                                   for key in ("validate_scad.sh", "check_rules.py", "incidents.py")},
                             usage_turns=sum(bool(r["usage"]) for r in cells))
    with tarfile.open(repeats / "regression-fixture-logs.tgz") as archive:
        logs = {}
        for member in archive.getmembers():
            if member.name.endswith(".log"):
                name = Path(member.name).stem
                logs[name] = archive.extractfile(member).read().decode("utf-8", errors="replace")
    outcomes = get_json(repeats / "regression-results.json")
    regression = dict(raw_exit_counts=dict(Counter(outcomes.values())), fixtures_logged=len(logs),
                      candidate_skips=[n for n, body in logs.items()
                                       if outcomes.get(n) == 0 and body.strip().startswith("SKIP")],
                      timeouts=[n for n, status in outcomes.items() if status == 124])
    raw = (repeats / "pipeline-full.log").read_text(encoding="utf-8-sig")
    raw_cases = re.findall(r"^([a-z0-9_]+): FAIL .*exit 5", raw, re.MULTILINE)
    pipeline = get_json(repeats / "comparison-summary.json")["pipeline"]
    return dict(rounds=rounds, bands=summary, regression=regression,
                pipeline=dict(raw_env_exit_cases=raw_cases, detected=pipeline["detected"],
                              controls_passed=pipeline["controls_passed"]))


def test_scorer_and_geometry(root, repeats):
    with tarfile.open(repeats / "cswa-repetitions.tgz") as archive:
        prefix = "runs/r3/noskill/c3_cswa_toolblock_q5"
        model = archive.extractfile(prefix + "/tool_block.scad").read().decode()
        old_stl = archive.extractfile(prefix + "/_score.stl").read()
    assert model.count("+ sqrt(slot_radius^2") == 1
    alternative = model.replace("+ sqrt(slot_radius^2", "- sqrt(slot_radius^2", 1)
    with tempfile.TemporaryDirectory(prefix="scad-repro-audit-") as temp:
        directory = Path(temp)
        masses = {}
        for label, src, backend in (("upper_1", model, "Manifold"), ("upper_2", model, "Manifold"),
                                    ("upper_3", model, "Manifold"), ("upper_cgal", model, "CGAL"),
                                    ("lower_1", alternative, "Manifold")):
            scad = directory / "tool_block.scad"
            stl = directory / f"{label}.stl"
            scad.write_text(src, encoding="utf-8")
            subprocess.run([os.environ["OPENSCAD"], "--backend="+backend, "--export-format", "binstl",
                            "-o", str(stl), str(scad)], capture_output=True, check=True, timeout=180)
            data = stl.read_bytes()
            mesh = trimesh.load(str(stl), force="mesh")
            masses[label] = dict(mass_g=float(mesh.volume)*0.0079, vertices=len(mesh.vertices),
                                 sha256=hashlib.sha256(data).hexdigest(), watertight=bool(mesh.is_watertight))
        spec = importlib.util.spec_from_file_location("benchmark_score", root / "bench/score.py")
        scorer = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(scorer)
        task = next(t for t in scorer.tasks if t["id"] == "c3_cswa_toolblock_q5")
        score_dir = directory / "score"
        score_dir.mkdir()
        (score_dir / "answer.json").write_text('{"mass_g":628.18,"unrequested_key":true}', encoding="utf-8")
        extra = scorer.score(task, str(score_dir))[:2]
        (score_dir / "answer.json").write_text('[]', encoding="utf-8")
        error = None
        try:
            scorer.score(task, str(score_dir))
        except AttributeError as exception:
            error = type(exception).__name__
        (score_dir / "params.scad").write_text("width=10;\n", encoding="utf-8")
        parts = score_dir / "parts"
        parts.mkdir()
        (parts / "tool_block.scad").write_text(model, encoding="utf-8")
        stale = score_dir / "_score.stl"
        stale.write_bytes(old_stl)
        invoke = subprocess.run

        def configured(args, *rest, **kwargs):
            native = {"openscad": os.environ["OPENSCAD"], "python3": sys.executable}.get(args[0], args[0])
            return invoke([native, *args[1:]], *rest, **kwargs)

        scorer.subprocess.run = configured
        try:
            render_success = scorer.renders(str(score_dir))
            kept_old_stl = stale.is_file() and stale.read_bytes() == old_stl
            stale_verdict = scorer.mass_gate(task, str(score_dir))
        finally:
            scorer.subprocess.run = invoke
    x = 57 + 29 * 22 / 34
    dy = math.sqrt(41**2 - (86-x)**2)
    return dict(circle_centres_mm=[[86, 22+dy], [86, 22-dy]], mass_runs=masses,
                scorer=dict(extra_keys_score=extra, non_object_error=error, default_render_success=render_success,
                            stale_stl_preserved=kept_old_stl, stale_mass_pass=stale_verdict[0],
                            stale_mass_detail=stale_verdict[1]))


def bore_metrics(repeats):
    results = {}
    with tarfile.open(repeats / "gear-motion-evidence.tgz") as archive:
        for mode in ("skill", "noskill"):
            for name in ("pinion", "spur"):
                stl = io.BytesIO(archive.extractfile(f"models/{mode}/_grade_{name}.stl").read())
                mesh = trimesh.load(stl, file_type="stl", force="mesh")
                sections = []
                for z in (-3.8, -2.0, 0.0, 2.0, 3.8):
                    cut = mesh.section(plane_origin=[0,0,z], plane_normal=[0,0,1])
                    bore = min((Polygon(line[:, :2]) for line in cut.discrete), key=lambda p:p.area)
                    center = Point(bore.centroid)
                    sections.append(dict(z_mm=z, area_equivalent_mm=2*(bore.area/math.pi)**0.5,
                                         centre_to_nearest_wall_mm=float(bore.boundary.distance(center))))
                results[f"{mode}/{name}"] = dict(watertight=bool(mesh.is_watertight), euler=int(mesh.euler_number),
                                                 min_central_gauge_diameter_mm=2*min(s["centre_to_nearest_wall_mm"] for s in sections),
                                                 sections=sections)
    return results


def test_cache(root):
    script = root / "scad-modeler/scripts/render_key.py"
    with tempfile.TemporaryDirectory(prefix="scad-cache-audit-") as temp:
        directory = Path(temp)
        main = directory / "model.scad"
        dimensions = directory / "params.scad"
        main.write_text("include <params.scad>\ncube(width);\n", encoding="utf-8")
        dimensions.write_text("width=8;\n", encoding="utf-8")

        def render_key(backend="Manifold"):
            return subprocess.run([sys.executable, str(script), "key", str(main), f"--backend={backend}"],
                                  capture_output=True, text=True, timeout=30)

        first = render_key()
        other_backend = render_key("CGAL")
        dimensions.write_text("width=10;\n", encoding="utf-8")
        other_dimensions = render_key()
        dimensions.unlink()
        missing_include = render_key()
        main.write_text('import("mesh.stl");\n', encoding="utf-8")
        imported_mesh = render_key()
    return dict(valid_keys=all(r.returncode == 0 for r in (first, other_backend, other_dimensions)),
                changes_with_backend=first.stdout != other_backend.stdout,
                changes_with_include_contents=first.stdout != other_dimensions.stdout,
                missing_include_exit=missing_include.returncode, imported_mesh_exit=imported_mesh.returncode)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    args = parser.parse_args()
    root = args.source.resolve()
    repeats = root / "bench/cswa-codex-repeats-2026-12-01"
    version = subprocess.run([os.environ["OPENSCAD"], "--version"], capture_output=True,
                             text=True, check=True, timeout=30)
    report = dict(environment=dict(openscad=(version.stdout + version.stderr).strip(), python=sys.version,
                                   packages={name: importlib.metadata.version(name)
                                             for name in ("numpy", "shapely", "trimesh")}))
    report.update(published_counts(repeats))
    report["geometry"] = test_scorer_and_geometry(args.source, repeats)
    report["bore"] = bore_metrics(repeats)
    report["cache"] = test_cache(root)
    Path(__file__).with_name("audit-evidence.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({"bands": report["bands"], "cache": report["cache"],
                      "bore_mm": {k: round(v["min_central_gauge_diameter_mm"], 6)
                                  for k, v in report["bore"].items()}}, indent=2))


if __name__ == "__main__":
    main()
