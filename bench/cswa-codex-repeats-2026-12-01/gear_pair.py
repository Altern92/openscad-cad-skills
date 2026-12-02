"""Grade a gear pair and optionally run the two Codex benchmark arms."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

import numpy as np
from shapely import affinity
from shapely.geometry import Polygon
import trimesh

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "cswa-codex-2026-12-01"))
from codex_bench import codex_options, run_task


def section(path, name):
    stl = path / f"_grade_{name}.stl"
    with tempfile.TemporaryDirectory(dir=path) as temp, (path / f"render-{name}.txt").open("wb") as log:
        fresh = Path(temp) / stl.name
        subprocess.run([os.environ["OPENSCAD"], "--backend=Manifold", "-o", str(fresh), str(path / f"{name}.scad")],
                       stdout=log, stderr=subprocess.STDOUT, check=True, timeout=600)
        if not fresh.is_file() or fresh.stat().st_size == 0:
            raise ValueError(f"{name}: export produced no nonempty STL")
        mesh = trimesh.load(str(fresh), force="mesh")
        fresh.replace(stl)
    if not mesh.is_watertight or mesh.body_count != 1 or not np.allclose(mesh.bounds[:,2], [-4,4], atol=0.05):
        raise ValueError(f"{name}: require one watertight 8 mm solid centred at z=0")
    planar = mesh.section(plane_origin=[0,0,0], plane_normal=[0,0,1])
    loops = sorted((Polygon(v[:,:2]) for v in planar.discrete), key=lambda p:p.area, reverse=True)
    if len(loops) != 2 or not all(p.is_valid for p in loops):
        raise ValueError(f"{name}: expected one bore and one outer contour")
    outer, bore = loops
    bore_d = 2 * (bore.area / np.pi) ** 0.5
    return outer, (bore.centroid.x, bore.centroid.y), bore_d


def teeth(poly, center, radius):
    out = np.linalg.norm(np.asarray(poly.exterior.coords) - center, axis=1) > radius
    return int(np.count_nonzero(out[1:] & ~out[:-1]))


def grade(path):
    pinion, pc, pd = section(path, "pinion")
    spur, sc, sd = section(path, "spur")
    answer = json.loads((path / "answer.json").read_text(encoding="utf-8-sig"))
    gaps, overlaps = [], []
    for angle in range(361):
        a = affinity.rotate(pinion, angle, origin=pc)
        b = affinity.rotate(spur, -angle/6, origin=sc)
        gaps.append(a.distance(b))
        overlaps.append(a.intersection(b).area)
    result = dict(samples=len(gaps), min_gap_mm=min(gaps), max_gap_mm=max(gaps),
                  max_overlap_mm2=max(overlaps), measured_center_mm=sc[0]-pc[0],
                  pinion_bore_mm=pd, spur_bore_mm=sd,
                  pinion_teeth=teeth(pinion,pc,5.5), spur_teeth=teeth(spur,sc,33),
                  reported_center_mm=answer["center_distance_mm"],
                  reported_ratio=answer["gear_to_pinion_turn_ratio"])
    result["pass"] = bool(max(overlaps)<=0.02 and max(gaps)<=0.30 and result["pinion_teeth"]==11
                          and result["spur_teeth"]==66 and np.allclose(pc,[0,0],atol=0.025)
                          and abs(pd-5)<=0.04 and abs(sd-5)<=0.04
                          and abs(sc[1])<=0.025 and abs(result["measured_center_mm"]-38.8453)<=0.05
                          and abs(result["reported_center_mm"]-result["measured_center_mm"])<=0.025
                          and abs(result["reported_ratio"]+1/6)<=0.001)
    return result


def main():
    if len(sys.argv)>1:
        print(json.dumps(grade(Path(sys.argv[1]).resolve()), indent=2))
        return
    temp = Path(tempfile.gettempdir()).resolve()
    root = temp / "openscad-gear-pair-2026-12-01"
    skills = temp / "cswa-codex-84c2bd5/skills"
    env = os.environ.copy()
    env.update(OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1", MKL_NUM_THREADS="1")
    cli = ["codex","--no-daemon","-a","on-request","exec","--ignore-user-config","--ephemeral",
           "--skip-git-repo-check","-s","workspace-write","-c","windows.sandbox=elevated","--json",*codex_options()]
    task = (
        "Design an external straight spur-gear pair in OpenSCAD: 11-tooth pinion and 66-tooth spur, module 1 mm, "
        "20-degree pressure angle, face width 8 mm, each with a 5 mm through bore. Use BOSL2 defaults for automatic "
        "profile shift and about 0.15 mm backlash. Determine centre spacing and phase to mesh without overlap. "
        "Position their axes at (0,0) and along positive X with both midplanes at z=0. Output root-level pinion.scad "
        "and spur.scad, each rendering its own gear in assembly coordinates. Write numeric center_distance_mm and "
        "gear_to_pinion_turn_ratio to answer.json. Pinion turns positively about Z, spur the other way. Work only "
        "in this directory. Do not look up answers, previous runs, or examples of this exact gear pair. Invoke "
        "OpenSCAD, Python and Bash with & $env:OPENSCAD, & $env:SCAD_PYTHON and & $env:SCAD_BASH. Proceed "
        "without interactive confirmation.\n")

    def run(mode):
        cwd = root / mode
        cwd.mkdir(parents=True, exist_ok=True)
        lead = (f"First read {skills.as_posix()}/openscad-cad/SKILL.md and "
                f"{skills.as_posix()}/scad-modeler/SKILL.md and follow them.\n\n" if mode == "skill" else "")
        prompt = lead + task
        (cwd / "prompt.txt").write_text(prompt,encoding="utf-8",newline="\n")
        print(f"[start] gear/{mode}",flush=True)
        row = dict(mode=mode, exit=run_task(cli,cwd,prompt,env))
        log = (cwd / "codex.jsonl").read_text(encoding="utf-8",errors="replace")
        row["completed"] = '"type":"turn.completed"' in log
        try:
            row.update(grade(cwd))
        except (OSError,ValueError,TypeError,KeyError,AttributeError,subprocess.SubprocessError) as error:
            row.update({"pass":False,"error":str(error)})
        print(f"[result] {json.dumps(row)}",flush=True)
        return row

    with ThreadPoolExecutor(max_workers=2) as pool:
        rows = list(pool.map(run,("skill","noskill")))
    Path(__file__).with_name("gear-results.json").write_text(json.dumps(rows,indent=2),encoding="utf-8")


if __name__ == "__main__":
    main()
