#!/usr/bin/env bash
# H5 (2026-11-14): install.sh installs only a commit on origin/main. Builds a throwaway repo from the
# CURRENT working tree (so an uncommitted install.sh is what gets tested), with a local bare repo as
# its "GitHub", and checks: clean clone installs (GenKit included), a dirty tracked file and an
# unpushed commit are refused with an empty target, --dev overrides, and the no-clone path
# (piped from curl) clones from the repo URL.
set -uo pipefail
SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
t=$(mktemp -d); trap 'rm -rf "$t"' EXIT
mkdir "$t/work" || exit 1
tar --exclude=.git --exclude=__pycache__ --exclude=build -cf - -C "$SRC" . |
    tar -xf - -C "$t/work" || exit 1
git init -q --bare -b main "$t/bare.git"
( cd "$t/work" && git init -q -b main && git add -A && git -c user.name=t -c user.email=t@t commit -qm init \
  && git remote add origin "$t/bare.git" && git push -q origin main ) || { echo "test_install: setup failed" >&2; exit 1; }
SCAD_SKILLS_REPO=$(git -C "$t/work" remote get-url origin)
export SCAD_SKILLS_REPO
fail() { echo "test_install: $*" >&2; exit 1; }

printf 'untracked local skill file\\n' > "$t/work/scad-modeler/local-draft.scad"
bash "$t/work/install.sh" --no-test "$t/a" || fail "clean clone: install failed"
[ ! -e "$t/a/scad-modeler/local-draft.scad" ] || fail "clean clone: untracked file was installed"
bash "$t/work/install.sh" --no-test "$t/a2" >/dev/null 2>&1 || fail "second clean install failed"
diff -r "$t/a" "$t/a2" >/dev/null || fail "second install differs from the first"
[ -f "$t/a/scad-modeler/kit/lib.scad" ] && [ -f "$t/a/scad-modeler/tests/genkit/run_all.sh" ] \
    && [ -f "$t/a/scad-modeler/gen/emit_part.py" ] || fail "clean clone: GenKit not installed"
grep -q "^disable-model-invocation" "$t/a/openscad-cad/SKILL.md" "$t/a/scad-modeler/SKILL.md" && fail "plain install must not add disable-model-invocation"
bash "$t/work/install.sh" --no-test --manual-only "$t/m" >/dev/null 2>&1 && grep -q "^disable-model-invocation: true" "$t/m/openscad-cad/SKILL.md" \
    && grep -q "^disable-model-invocation: true" "$t/m/scad-modeler/SKILL.md" \
    || fail "--manual-only did not mark openscad-cad"

# --register-hook (2026-11-28): adds the Stop gate once, keeps other hooks, refuses a broken settings file
S="$t/settings.json"; echo '{"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "echo other"}]}]}, "x": 1}' > "$S"
SCAD_SETTINGS="$S" bash "$t/work/install.sh" --no-test --register-hook "$t/h" >/dev/null 2>&1 || fail "--register-hook: install failed"
SCAD_SETTINGS="$S" bash "$t/work/install.sh" --no-test --register-hook "$t/h" >/dev/null 2>&1 || fail "--register-hook: second run failed"
SCAD_HOOK_EXPECTED="$t/h/scad-modeler/hooks/scad_stop_gate.py" MSYS2_ENV_CONV_EXCL=SCAD_HOOK_EXPECTED \
  python3 - "$S" <<'PY' || fail "--register-hook: wrong settings: $(cat "$S")"
import json, os, sys
d = json.load(open(sys.argv[1])); cmds = [h["command"] for e in d["hooks"]["Stop"] for h in e["hooks"]]
assert d["x"] == 1 and "echo other" in cmds, cmds
assert sum("scad_stop_gate.py" in c for c in cmds) == 1, cmds
assert "python3 " + os.environ["SCAD_HOOK_EXPECTED"] in cmds, cmds
PY
echo '{broken' > "$S"
SCAD_SETTINGS="$S" bash "$t/work/install.sh" --no-test --register-hook "$t/h" >/dev/null 2>&1 && fail "--register-hook: broken settings accepted"
[ "$(cat "$S")" = '{broken' ] || fail "--register-hook: broken settings overwritten"

echo "# dirty" >> "$t/work/scad-modeler/SKILL.md"
bash "$t/work/install.sh" --no-test "$t/b" >/dev/null 2>&1 && fail "dirty tree: install did not refuse"
[ -e "$t/b" ] && fail "dirty tree: target was written"
o=$(bash "$t/work/install.sh" --no-test --dev "$t/d" 2>&1)
echo "$o" | grep -q 'WARNING: deploying unpushed dev tree' || fail "--dev: no WARNING: $o"
[ -f "$t/d/scad-modeler/SKILL.md" ] || fail "--dev: nothing installed"

( cd "$t/work" && git -c user.name=t -c user.email=t@t commit -qam local ) || fail "setup commit"
bash "$t/work/install.sh" --no-test "$t/c" >/dev/null 2>&1 && fail "unpushed commit: install did not refuse"
[ -e "$t/c" ] && fail "unpushed commit: target was written"

SCAD_SKILLS_SRC="$t/managed" bash -s -- --no-test "$t/p" < "$t/work/install.sh" >/dev/null 2>&1 || fail "piped install failed"
[ -f "$t/p/scad-modeler/kit/lib.scad" ] && [ -d "$t/managed/.git" ] || fail "piped install did not clone from the repo URL"
grep -q '# dirty' "$t/p/scad-modeler/SKILL.md" && fail "piped install took the local tree, not origin/main"
echo "test_install: tracked, repeatable installs and installer guards OK"
