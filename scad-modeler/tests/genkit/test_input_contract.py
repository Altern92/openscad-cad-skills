"""GenKit input errors must fail without writing a project."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

EMITTER = Path(os.environ.get("GENKIT_TEST_EMITTER", Path(__file__).resolve().parents[2] / "gen/emit_part.py"))
SOURCE = {"brief": "Box with lid", "date": "2026-12-02"}


class InputContractTest(unittest.TestCase):
    def generate(self, source, check=False):
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            request = folder / "genkit_input.json"
            request.write_text(source, encoding="utf-8")
            output = folder / "generated"
            args = ["--check"] if check else ["-o", str(output)]
            result = subprocess.run([sys.executable, str(EMITTER), str(request), *args],
                                    capture_output=True, text=True)
            return result, output.exists()

    def test_bad_json_types_and_numbers(self):
        for text, diagnostic in (("[]", "expected a JSON object"),
                                 ('{"kind":{}}', "kind must be a string"),
                                 ('{"kind":"plate","params":{"w":NaN}}', "finite number"),
                                 ('{"kind":"plate","params":{"w":1e309}}', "finite number")):
            with self.subTest(text=text):
                result, wrote = self.generate(text)
                self.assertEqual(result.returncode, 4)
                self.assertIn(diagnostic, result.stderr)
                self.assertNotIn("Traceback", result.stderr)
                self.assertFalse(wrote)

    def test_lip_geometry_requires_usable_space_before_write(self):
        spec = {"version":1,"kind":"box_with_lid","source":SOURCE,
                "params":{"w":60,"d":40,"h":10,"floor":8,"lip":4}}
        for check in (False, True):
            with self.subTest(check=check):
                result, wrote = self.generate(json.dumps(spec), check)
                self.assertEqual(result.returncode, 4)
                self.assertIn("usable cavity depth 2 mm", result.stderr)
                self.assertFalse(wrote)
        spec["params"]["lip"] = 1.8
        result, wrote = self.generate(json.dumps(spec))
        self.assertEqual(result.returncode, 0)
        self.assertTrue(wrote)


    def test_project_moves_without_source_kit(self):
        for kind, params, names in (
            ("plate", {"w": 20, "d": 20, "t": 4}, ("part.scad",)),
            ("box_with_lid", {"w": 24, "d": 24, "h": 12}, ("assembly.scad", "parts/box.scad", "parts/lid.scad")),
        ):
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as work:
                root = Path(work)
                kit = root / "original kit"
                shutil.copytree(EMITTER.parents[1] / "kit", kit)
                request = root / "genkit_input.json"
                request.write_text(json.dumps({"version": 1, "kind": kind, "params": params, "source": SOURCE}),
                                   encoding="utf-8")
                project = root / "generated"
                output = project / names[0]
                result = subprocess.run([sys.executable, str(EMITTER), str(request), "--kit-root", str(kit),
                                         "-o", str(output)], capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stderr)
                kit.rename(root / "removed kit")
                moved = project.rename(root / "moved project")
                for name in names:
                    model = moved / name
                    mesh = model.with_suffix(".stl")
                    result = subprocess.run([os.environ.get("OPENSCAD", "openscad"), "--hardwarnings",
                                             "-o", str(mesh), str(model)], capture_output=True, text=True)
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assertGreater(mesh.stat().st_size, 0)


if __name__ == "__main__":
    unittest.main()
