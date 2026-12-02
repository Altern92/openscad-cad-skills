#!/usr/bin/env bash
# The canonical fork mirrors the installed organic payload, even where rsync is unavailable.
set -euo pipefail
deploy="$SCAD_MODELER_SCRIPTS/../../scripts/deploy_to_canon.sh"
if [ -n "${CANON_FORK_DEPLOY_UNDER_TEST:-}" ]; then deploy="$CANON_FORK_DEPLOY_UNDER_TEST"; fi
t=$(mktemp -d)
trap 'rm -rf -- "$t"' EXIT
repo="$t/repo"
dst="$t/canon/skills"
fork="$t/canon/skills-forks/dsh/openscad-organic"
mkdir -p "$repo/scripts" "$repo/openscad-organic" "$repo/scad-modeler/scripts" \
    "$dst/openscad-organic" "$dst/scad-modeler/tests" "$fork" "$t/bin"
cp "$deploy" "$repo/scripts/deploy_to_canon.sh"
printf '%s\n' 'exit 0' > "$repo/scripts/test_install.sh"
printf '%s\n' 'exit 0' > "$repo/scripts/test_plugin.sh"
printf '%s\n' 'pass' > "$repo/scad-modeler/scripts/incidents.py"
printf '%s\n' 'echo "Regression suite: fixture stub passed"' > "$dst/scad-modeler/tests/run_all.sh"
cat > "$repo/install.sh" <<'STUB'
for dst in "$@"; do :; done
printf '%s\n' '---' 'name: openscad-organic' '---' > "$dst/openscad-organic/SKILL.md"
printf '%s\n' 'installed payload' > "$dst/openscad-organic/tracked.scad"
STUB
printf '%s\n' 'working tree copy' > "$repo/openscad-organic/tracked.scad"
printf '%s\n' 'local draft' > "$repo/openscad-organic/local-only.scad"
printf '%s\n' '---' 'name: local-draft' '---' > "$repo/openscad-organic/SKILL.md"
printf '%s\n' '#!/bin/sh' 'echo "rsync is unavailable in this fixture" >&2' 'exit 127' > "$t/bin/rsync"
chmod +x "$t/bin/rsync"
export PATH="$t/bin:$PATH"
printf '%s\n' 'old payload' > "$fork/stale.scad"
bash "$repo/scripts/deploy_to_canon.sh" "$dst"
cmp "$dst/openscad-organic/tracked.scad" "$fork/tracked.scad"
grep -q '^name: openscad-organic$' "$fork/SKILL.md"
grep -q '^disable-model-invocation: true$' "$fork/SKILL.md"
[ ! -e "$fork/local-only.scad" ] && [ ! -e "$fork/stale.scad" ]
cp -R "$fork" "$t/first"
bash "$repo/scripts/deploy_to_canon.sh" "$dst"
diff -r "$t/first" "$fork"
echo 'PASS: canonical organic fork mirrors the installed files without rsync'
