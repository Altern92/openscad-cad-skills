"""Download the pinned OpenSCAD snapshot and verify its upstream SHA-256."""
import hashlib
import json
from pathlib import Path
import shutil
import sys
import urllib.request

lock = json.loads(Path(__file__).with_name("toolchain-reference.json").read_text(encoding="utf-8"))
asset = lock["openscad"][sys.argv[1]]
try:
    with urllib.request.urlopen(asset["url"], timeout=60) as source, open(sys.argv[2], "wb") as target:
        shutil.copyfileobj(source, target)
    with open(sys.argv[2], "rb") as binary:
        digest = hashlib.file_digest(binary, "sha256").hexdigest()
    if digest != asset["sha256"]:
        raise ValueError(f"OpenSCAD checksum mismatch: {digest}")
except Exception:
    Path(sys.argv[2]).unlink(missing_ok=True)
    raise
