"""Fetch the pinned CAD executable and the library sources used by parity CI."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import urllib.request
import zipfile

ROOT = Path(sys.argv[1]).resolve()
ROOT.mkdir(parents=True, exist_ok=True)
LOCK = json.loads(Path(__file__).with_name("toolchain.json").read_text(encoding="utf-8"))
system = "windows" if os.name == "nt" else "linux"
asset = LOCK["openscad"][system]
archive = ROOT / Path(asset["url"]).name
with urllib.request.urlopen(asset["url"], timeout=120) as source, archive.open("wb") as target:
    shutil.copyfileobj(source, target)
with archive.open("rb") as source:
    if hashlib.file_digest(source, "sha256").hexdigest() != asset["sha256"]:
        raise ValueError(f"{archive.name}: wrong SHA-256")
if system == "windows":
    with zipfile.ZipFile(archive) as source:
        source.extractall(ROOT)
    program = next(ROOT.rglob("openscad.com"))
else:
    archive.chmod(archive.stat().st_mode | stat.S_IXUSR)
    subprocess.run([str(archive), "--appimage-extract"], cwd=ROOT, stdout=subprocess.DEVNULL, check=True)
    program = ROOT / "squashfs-root" / "AppRun"
archive.unlink()
libraries = ROOT / "libraries"
libraries.mkdir(exist_ok=True)
for name, url, revision in LOCK["libraries"]:
    dest = libraries / name
    subprocess.run(["git", "init", "-q", dest], check=True)
    subprocess.run(["git", "-C", dest, "fetch", "-q", "--depth", "1", url, revision], check=True)
    subprocess.run(["git", "-C", dest, "checkout", "-q", "--detach", "FETCH_HEAD"], check=True)

with open(os.environ["GITHUB_ENV"], "a", encoding="utf-8") as env:
    env.write(f"OPENSCAD={program.as_posix()}\nOPENSCADPATH={libraries.as_posix()}\n")
