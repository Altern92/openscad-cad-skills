"""Reproduce the GenKit input, relocation and assembly findings."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

import trimesh


def run(argv, directory):
    return subprocess.run(argv, cwd=directory, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=90)


def result(process):
    lines = process.stderr.strip().splitlines()
    diagnostics = [
        line for line in [*lines, *process.stdout.strip().splitlines()]
        if line.startswith(("ERROR:", "WARNING:", "Traceback", "FAIL", "Current top level"))
    ]
    selected = list(dict.fromkeys([*diagnostics[:4], *lines[-1:]]))
    sanitized = []
    for line in selected:
        line = re.sub(r'(in file )[^,]*[/\\]([^,/\\]+)(, line \d+)', r'\1\2\3', line)
        line = re.sub(r'(?i)[a-z]:[\\/](?:[^"<>]*[\\/])([^\\/"<>]+\.(?:py|scad))', r'\1', line)
        sanitized.append(line)
    return {"exit": process.returncode, "diagnostics": sanitized}


def mesh_volume(file):
    return float(trimesh.load(file, force="mesh").volume)


def probe(source, directory):
    generator = source / "scad-modeler/gen/emit_part.py"
    openscad = os.environ.get("OPENSCAD", "openscad")
    environment = run([openscad, "--version"], directory)
    findings = {"environment": {"openscad": (environment.stdout + environment.stderr).strip(),
                                "python": sys.version.split()[0]}}
    kit = source / "scad-modeler/kit"
    spec = directory / "requirements.json"

    def generate(params, output=None, custom_kit=kit):
        spec.write_text(params if isinstance(params, str) else json.dumps(params), encoding="utf-8")
        command = [sys.executable, generator, spec, "--kit-root", custom_kit]
        command.extend(["--check"] if output is None else ["-o", output])
        return run(command, directory)

    def render(model, output, *definitions):
        return run([openscad, "--backend=Manifold", "--export-format", "binstl",
                    *definitions, "-o", output, model], directory)

    def requirements(kind, **params):
        return {"version": 1, "kind": kind, "params": params,
                "source": {"brief": "Deterministic GenKit audit", "date": "2026-12-01"}}

    valid_request = requirements("plate", w=60, d=40, t=3)
    findings["invalid_input"] = {
        "array_root": result(generate("[]")),
        "mapping_kind": result(generate({"version": 1, "kind": {}, "params": {}})),
        "non_finite": result(generate(requirements("plate", w=float("nan"), d=40, t=3))),
    }
    valid_check = generate(valid_request)
    findings["shared_input_name"] = {
        "genkit": result(valid_check),
        "intake": result(run([sys.executable, source / "scad-modeler/scripts/check_intake.py"], directory)),
    }
    short_plate = requirements("plate", w=60, d=40, t=0.5)
    thin_scad = directory / "thin.scad"
    findings["schema_vs_render"] = {"check": result(generate(short_plate)),
                                    "generate": result(generate(short_plate, thin_scad)),
                                    "render": result(render(thin_scad, directory / "thin.stl"))}

    reloc = directory / "temporary-kit-install"
    reloc.mkdir()
    for subdir in ("first", "second"):
        shutil.copytree(kit, reloc / subdir)
    portable = valid_request
    models = [directory / "first.scad", directory / "second.scad"]
    for name, model in zip(("first", "second"), models):
        generate(portable, model, reloc / name).check_returncode()
    first_export = render(models[0], directory / "before-move.stl")
    (reloc / "first").rename(reloc / "moved")
    second_export = render(models[0], directory / "after-move.stl")
    findings["relocation"] = {
        "scad_sha256": [hashlib.sha256(model.read_bytes()).hexdigest() for model in models],
        "same_after_include_path_redaction": len({
            re.sub(r"(?m)^include <.*[/\\]([^/\\>]+)>", r"include <KIT/\1>",
                   model.read_text(encoding="utf-8")) for model in models
        }) == 1,
        "before": result(first_export), "after": result(second_export),
    }

    findings["assembly"] = {}
    for name, height, floor, lip in (("normal", 20, 2.4, 1.8), ("deep_lip", 10, 8, 4)):
        project = directory / name
        request = requirements("box_with_lid", w=60, d=40, h=height, floor=floor, lip=lip)
        input_check = generate(request)
        run_generator = generate(request, project)
        run_generator.check_returncode()
        model = project / "assembly.scad"
        meshes = {}
        for part in ("assembly", "box", "lid"):
            output = project / (part + ".stl")
            flags = [] if part == "assembly" else ["-D", 'MODE="part"', "-D", f'PART="{part}"']
            render(model, output, *flags).check_returncode()
            meshes[part] = mesh_volume(output)
        findings["assembly"][name] = {
            "check_exit": input_check.returncode, "meshes_mm3": meshes,
            "measured_overlap_mm3": meshes["box"] + meshes["lid"] - meshes["assembly"],
            "declared_interference_mm": json.loads((project / "joints.json").read_text(
                encoding="utf-8"))["contacts"][0]["expected_interference_mm"],
        }
    return findings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="openscad-genkit-audit-") as temp:
        directory = Path(temp)
        findings = probe(args.source.resolve(), directory)
        data = json.dumps(findings, indent=2, ensure_ascii=False)
        args.output.write_text(data + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
