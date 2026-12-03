"""Shared serialization and comparison for the standalone parity tools."""
import hashlib
import json
import math
import os
from pathlib import Path, PurePosixPath
import re
import stat
import tempfile

CHECK_RESULT = re.compile(r"^\s*CHECK_RESULT\s+([A-Za-z0-9_]+)=([A-Z_]+)\b")
VERDICT = re.compile(r"^\s*(?:CHECK_RESULT\b|PASS\b|FAIL\b|INCONCLUSIVE\b)")
NUMBER = r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?"
QUANTITY = re.compile(
    rf"(?P<value>{NUMBER}(?:\s*(?:,|x|\u00d7)\s*{NUMBER})*)\s*[\]\)]?\s*"
    r"(?P<unit>kg\s*[\u00b7\u22c5*]\s*m(?:\^?2|\u00b2)|mm(?:\^?3|\u00b3)?|g)(?![\w^])"
)
TEXT_SUFFIXES = {".scad", ".json", ".lock", ".py", ".sh", ".yaml", ".yml", ".md"}
IGNORED = {".git", "__pycache__", ".pytest_cache", ".venv", "venv"}
ENV_KEYS = {"OPENSCAD", "OPENSCAD_VERSION", "OPENSCADPATH", "BACKEND", "BUILD_DIR", "PAUSE_AT",
            "PYTHONUTF8", "PYTHONIOENCODING", "PYTHONHASHSEED", "HOME"}
LOCAL_ENV = {"SCAD_PYTHON", "SCAD_PY", "SCAD_VENV", "SCAD_BASH", "SCAD_STEP_VENV", "SCAD_FEA_VENV",
             "SCAD_RECEIPT_KEY", "SCAD_VALIDATION_LOG", "SCAD_STOP_LOG"}

OPTIONAL_VENVS = {
    "SCAD_FEA_VENV": ("venv-fea", {"check_fea.py", "check_dynamics.py", "check_rules.py", "validate_scad.sh"}),
    "SCAD_STEP_VENV": ("venv-step", {"check_step.py", "check_rules.py", "validate_scad.sh"}),
}


def write_json(path, obj):
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


class Paths:
    markers = re.compile(r"@/(repo|work|lib\d+)(?=/|$)")

    def __init__(self, roots, aliases=None):
        self.original_roots = {name: Path(path).absolute() for name, path in roots.items()}
        self.roots = {name: path.resolve() for name, path in self.original_roots.items()}
        pairs = [
            (spelling, name)
            for name, original in roots.items()
            for path in (Path(original), self.roots[name])
            for spelling in (str(path), path.as_posix())
        ]
        pairs += [(alias, name) for name, values in (aliases or {}).items() for alias in values]
        if os.name == "nt":
            pairs += [
                ("/" + path[0].lower() + path[2:], name)
                for path, name in pairs if re.match(r"^[A-Za-z]:/", path)
            ]
        self.aliases = {self.path_key(path): name for path, name in pairs if path}
        flags = re.IGNORECASE if os.name == "nt" else 0
        alternatives = []
        for alias in sorted(self.aliases, key=len, reverse=True):
            # Also match escaped Windows paths inside JSON and mixed MSYS/Windows separators.
            pattern = re.escape(alias)
            if os.name == "nt":
                pattern = pattern.replace("/", r"(?:/|\\{1,2})")
            alternatives.append(pattern)
        self.pattern = re.compile(
            r"(?<![\w./\\])(?:" + "|".join(alternatives) + r")(?=[/\\]|$|[\s\"'<>:;])", flags)

    @staticmethod
    def path_key(path):
        path = path.rstrip("/\\")
        return re.sub(r"[\\/]+", "/", path).casefold() if os.name == "nt" else path

    def encode(self, value):
        value = self.pattern.sub(lambda m: "@/" + self.aliases[self.path_key(m[0])], value)
        return re.sub(r"@/(?:repo|work|lib\d+)[^\r\n\"'<>]*", lambda m: re.sub(r"[\\\\]+", "/", m[0]), value)

    def decode(self, value):
        return self.markers.sub(lambda m: self.roots[m[1]].as_posix(), value)

    def relative(self, path):
        path = Path(path).resolve()
        for name, root in sorted(self.roots.items(), key=lambda item: len(str(item[1])), reverse=True):
            if path.is_relative_to(root):
                rest = path.relative_to(root).as_posix()
                return name if rest == "." else f"{name}/{rest}"
        return None

    def target(self, relative):
        value = PurePosixPath(relative)
        if not value.parts or value.parts[0] not in self.roots or ".." in value.parts:
            raise ValueError(f"Invalid corpus path: {relative}")
        root = self.roots[value.parts[0]]
        target = root.joinpath(*value.parts[1:]).resolve()
        if not target.is_relative_to(root):
            raise ValueError(f"Corpus path escapes its root: {relative}")
        return target


def units(text):
    rows = []
    for line in text.splitlines():
        # Echoed SCAD source is not a measured value.
        if line.lstrip().startswith(("ECHO:", "TRACE:")):
            continue
        for match in QUANTITY.finditer(line):
            unit = match["unit"]
            unit = ("kg*m2" if unit.startswith("kg") else "mm3" if unit.startswith("mm") and unit != "mm" else unit)
            for value in re.findall(NUMBER, match["value"]):
                rows.append({"unit": unit, "value": float(value)})
    return rows


def observed(stdout, stderr, paths):
    text = paths.encode((stdout + b"\n" + stderr).decode("utf-8", errors="replace"))
    lines = [line.strip() for line in text.splitlines() if VERDICT.match(line)]
    gates = {f"{m[1]}={m[2]}" for line in lines if (m := CHECK_RESULT.match(line))}
    return {"verdict_lines": lines, "gates": sorted(gates), "numbers": units(text)}


def differences(expected, actual):
    result = []
    if expected["exit_code"] != actual["exit_code"]:
        result.append(f"exit code {expected['exit_code']} != {actual['exit_code']}")
    if set(expected["gates"]) != set(actual["gates"]):
        result.append(f"gates {expected['gates']} != {actual['gates']}")
    left, right = expected["numbers"], actual["numbers"]
    if len(left) != len(right):
        result.append(f"quantity count {len(left)} != {len(right)}")
    for pos, (a, b) in enumerate(zip(left, right), 1):
        unit = a["unit"]
        tolerance = {"abs_tol": 1e-3, "rel_tol": 0} if unit in ("mm", "mm3") else {"rel_tol": 1e-6}
        if unit != b["unit"] or not math.isclose(a["value"], b["value"], **tolerance):
            result.append(f"quantity {pos}: {a['value']} {unit} != {b['value']} {b['unit']}")
    return result


def blob(store, data):
    sha = hashlib.sha256(data).hexdigest()
    target = store / sha
    if not target.is_file():
        with tempfile.NamedTemporaryFile(dir=store, delete=False) as handle:
            handle.write(data)
        os.replace(handle.name, target)
    return sha


def file_entry(path, store):
    data = path.read_bytes()
    info = path.stat()
    return {"sha256": blob(store, data), "size": len(data), "mode": stat.S_IMODE(info.st_mode),
            "mtime_ns": info.st_mtime_ns}


def files_under(path, directories=None):
    if path.is_file() and not path.is_symlink():
        yield path
    elif path.is_dir() and not path.is_symlink():
        for directory, dirs, names in os.walk(path):
            if directories is not None:
                directories.add(directory)
            dirs[:] = [name for name in dirs if name not in IGNORED and not (Path(directory) / name).is_symlink()]
            for name in names:
                file = Path(directory) / name
                if file.is_file() and not file.is_symlink():
                    yield file


def restore(root, entry, path, source_paths, target_paths):
    sha = entry["sha256"]
    if not re.fullmatch(r"[a-f0-9]{64}", sha):
        raise ValueError(f"Invalid input digest: {sha}")
    source = root / sha
    data = source.read_bytes()
    if hashlib.sha256(data).hexdigest() != sha:
        raise ValueError(f"Corrupt corpus blob: {sha}")
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.suffix.lower() in TEXT_SUFFIXES or data.startswith(b"#!"):
        try:
            old = data.decode("utf-8")
        except UnicodeDecodeError:
            pass
        else:
            rebased = target_paths.decode(source_paths.encode(old))
            if rebased != old:
                data = rebased.encode("utf-8")
    path.write_bytes(data)
    path.chmod(entry["mode"])
    if "mtime_ns" in entry:
        os.utime(path, ns=(entry["mtime_ns"], entry["mtime_ns"]))
