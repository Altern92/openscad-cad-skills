"""P84 cache-safety probe. Run with native OpenSCAD and optionally BOSL2 configured."""
import hashlib
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scad-modeler" / "scripts"))
import render_key

os.environ.setdefault("OPENSCAD_VERSION", "p84-probe")
openscad = os.environ.get("OPENSCAD", "openscad")
with tempfile.TemporaryDirectory(prefix="openscad-p84-") as directory:
    root = Path(directory)
    source = root / "main.scad"
    source.write_text("include <BOSL2/std.scad>\ncube(2);\n", encoding="utf-8")
    print(f"BOSL2 std include: {'bypass' if render_key.key(str(source), []) is None else 'key present'}")

    library = root / "library.scad"
    external = root / "external"
    external.mkdir()
    asset = external / "shape.stl"
    geometry = root / "geometry.scad"
    output = root / "out.stl"
    library.write_text("module asset(file) { import(file=file); }\n", encoding="utf-8")
    source.write_text(f'use <library.scad>\nasset("{asset.as_posix()}");\n', encoding="utf-8")
    print(f"Current code with a library import: {'bypass' if render_key.key(str(source), []) is None else 'key present'}")

    # Model the proposed exemption for this case. The only import call is in library.scad.
    render_key.READS_FILES = re.compile(rb"(?!)")
    keys, outputs = [], []
    for size in (2, 4):
        geometry.write_text(f"cube({size});\n", encoding="utf-8")
        subprocess.run([openscad, "-o", str(asset), str(geometry)], check=True, capture_output=True)
        subprocess.run([openscad, "-o", str(output), str(source)], check=True, capture_output=True)
        keys.append(render_key.key(str(source), []))
        outputs.append(hashlib.sha256(output.read_bytes()).hexdigest())

    print(f"Library and project SCAD unchanged: True")
    print(f"Exempted library import gives the same key: {keys[0] is not None and keys[0] == keys[1]}")
    print(f"Rendered STL changed: {outputs[0] != outputs[1]}")
    if not keys[0] or keys[0] != keys[1] or outputs[0] == outputs[1]:
        sys.exit("The stale-cache counterexample did not reproduce.")
