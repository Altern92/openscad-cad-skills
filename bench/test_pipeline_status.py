"""Deterministic regressions for benchmark verdict accounting."""
import contextlib
import importlib.util
import io
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import pipeline_bench


def load_genkit():
    path = Path(__file__).resolve().parents[1] / "scad-modeler/tests/genkit/geom_mutation.py"
    spec = importlib.util.spec_from_file_location("geom_mutation", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class OutcomeTests(unittest.TestCase):
    def test_pipeline_matches_both_status_and_exit(self):
        for rc, status, expected in ((2, "INCONCLUSIVE", 1), (5, "FAIL", 1), (1, "FAIL", 0)):
            with self.subTest(rc=rc, status=status):
                validator = subprocess.CompletedProcess([], rc, f"CHECK_RESULT dimensions={status}\n", "")
                with patch("sys.argv", ["pipeline_bench", "--only", "thinner_plate"]), \
                     patch.object(subprocess, "run", return_value=validator), contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(pipeline_bench.main(), expected)
        self.assertEqual(pipeline_bench.expected_outcome("wrong_library_version", "env"), ("FAIL", 5))
        self.assertEqual(pipeline_bench.expected_outcome("motion_without_assembly", "motion"), ("INCONCLUSIVE", 2))

    def test_environment_and_inconclusive_do_not_kill_mutants(self):
        geom = load_genkit()
        job = ("plate", "size", "small", "cube(1);")
        cases = ((5, "env=FAIL", "error"), (2, "dimensions=INCONCLUSIVE", "error"),
                 (1, "dimensions=FAIL", "killed_gate"))
        for rc, verdict, expected in cases:
            with self.subTest(rc=rc, verdict=verdict):
                render = subprocess.CompletedProcess([], 0, "", "")
                validator = subprocess.CompletedProcess([], rc, f"CHECK_RESULT {verdict}\n", "")
                with patch.object(subprocess, "run", side_effect=[render, validator]):
                    self.assertEqual(geom.gate_run(job)[3], expected)


if __name__ == "__main__":
    unittest.main()
