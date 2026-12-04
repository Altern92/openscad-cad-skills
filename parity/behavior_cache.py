"""Track pre-existing check_behavior render cache hits across temporary roots."""
import json
from pathlib import Path
import runpy
import shutil
import sys
import threading

from common import Paths, write_json


def main():
    mode, metadata, script, *args = sys.argv[1:]
    metadata = Path(metadata)
    config = json.loads(metadata.read_text(encoding="utf-8"))
    paths = Paths(config["roots"], config.get("aliases"))
    inputs = config["files"]
    hits = {}
    seen = set()
    lock = threading.Lock()

    def profile(frame, event, output):
        if event != "return" or not isinstance(output, str):
            return
        if frame.f_code.co_name != "cached" or frame.f_code.co_filename != script:
            return
        values = frame.f_locals
        key = json.dumps([paths.encode(values["scad"]),
                          [paths.encode(arg) for arg in values["args"]], values["ext"]])
        with lock:
            if key in seen:
                return
            seen.add(key)
            if mode == "record":
                path = paths.relative(output)
                if path in inputs and Path(output).is_file():
                    hits[key] = path
            elif key in inputs and not Path(output).exists():
                shutil.copyfile(paths.target(inputs[key]), output)

    threading.setprofile(profile)
    sys.setprofile(profile)
    sys.argv = [script, *args]
    sys.path[0] = str(Path(script).parent)
    try:
        runpy.run_path(script, run_name="__main__")
    finally:
        sys.setprofile(None)
        threading.setprofile(None)
        if mode == "record":
            write_json(metadata, hits)


if __name__ == "__main__":
    main()
