#!/usr/bin/env bash
# Run bench tasks headless on the Claude subscription (no API key), one fresh dir per task, resumable.
# Usage: run_bench.sh [task_id ...]   (default: all not yet run). Model: $BENCH_MODEL (default opus).
# Tools are allow-listed (no permission bypass); a denied tool just fails inside the run.
set -uo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"; runs="${BENCH_RUNS_DIR:-$here/runs}"; mkdir -p "$runs" || exit 1
ids=("$@"); [ ${#ids[@]} -gt 0 ] || ids=($(python3 -c "import json;[print(t['id']) for t in json.load(open('$here/tasks.json'))['tasks']]"))
model="${BENCH_MODEL:-opus}"
cli_version=$(claude --version 2>/dev/null || true)
skill_root="${CLAUDE_CONFIG_DIR:-$HOME/.claude}/skills"
for id in "${ids[@]}"; do
  d="$runs/$id"; [ -s "$d/claude.json" ] && { echo "skip $id (done)"; continue; }
  mkdir -p "$d"
  prompt=$(python3 - "$here/tasks.json" "$id" <<'PY'
import json, sys
t = next(t for t in json.load(open(sys.argv[1]))["tasks"] if t["id"] == sys.argv[2])
keys = ", ".join(t["answer_keys"])
print(f"/{t['skill']} {t['prompt']}\n\nWork in the current directory. When done, write answer.json here: one JSON object "
      f"with exactly these numeric keys: {keys}. Units are in the key names. Do not ask questions; make reasonable assumptions.")
PY
)
  printf '%s' "$prompt" > "$d/prompt.txt"
  python3 - "$here" "$d" "$id" "$model" "$cli_version" "$skill_root" <<'PY' || exit 1
import hashlib, json, subprocess, sys
from pathlib import Path

here, run, task_id, model, cli_version, skill_root = sys.argv[1:]
here, run, skill_root = Path(here), Path(run), Path(skill_root)
skill = next(item["skill"] for item in json.loads((here / "tasks.json").read_text(encoding="utf-8"))["tasks"]
             if item["id"] == task_id)
scorer = here / "score.py"
git = subprocess.run(["git", "-C", str(here), "log", "-1", "--format=%H", "--", "score.py"],
                     capture_output=True, text=True)
commit_marker = skill_root / "scad-modeler" / "INSTALLED_COMMIT"
source = skill_root / skill / "SKILL.md"
spec = {
    "task": task_id,
    "model": model,
    "reasoning": None,
    "cli_version": cli_version or None,
    "skill": skill,
    "skill_commit": commit_marker.read_text(encoding="utf-8").strip() if source.is_file() and commit_marker.is_file() else None,
    "skill_sha256": hashlib.sha256(source.read_bytes()).hexdigest() if source.is_file() else None,
    "scorer_commit": git.stdout.strip() or None,
    "scorer_sha256": hashlib.sha256(scorer.read_bytes()).hexdigest(),
    "prompt_sha256": hashlib.sha256((run / "prompt.txt").read_bytes()).hexdigest(),
}
temp = run / "run-spec.json.tmp"
temp.write_text(json.dumps(spec, indent=2) + "\n", encoding="utf-8")
temp.replace(run / "run-spec.json")
PY
  echo "run $id ($(date -u +%H:%MZ))"
  ( cd "$d" && perl -e 'alarm shift; exec @ARGV' 2700 env -u ANTHROPIC_API_KEY claude -p "$prompt" --model "$model" --output-format json \
      --permission-mode acceptEdits \
      --allowedTools "Read" "Write" "Edit" "Glob" "Grep" "Skill" "Bash(openscad:*)" "Bash(bash:*)" "Bash(python3:*)" \
                     "Bash(ls:*)" "Bash(mkdir:*)" "Bash(cat:*)" "Bash(cp:*)" "Bash(uv:*)" \
                     "Bash($HOME/.local/share/scad-modeler/venv/bin/python:*)" "Bash(env:*)" "Bash(PATH=*)" \
      < /dev/null > claude.json.tmp 2> stderr.txt ) ; echo "rc=$?" >> "$d/stderr.txt"
  if [ -s "$d/claude.json.tmp" ]; then mv "$d/claude.json.tmp" "$d/claude.json"; else echo "  $id: empty output, see $d/stderr.txt"; fi
done
python3 "$here/score.py" "$runs"
