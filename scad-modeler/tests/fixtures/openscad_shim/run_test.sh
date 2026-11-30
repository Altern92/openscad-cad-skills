#!/usr/bin/env bash
# 2026-11-29: OpenSCAD 2026.10.11 segfaults ~0.1 s after launch now and then (startup race: main thread
# setlocale vs Qt's SandboxChecker thread in localeconv_l; 6 crash reports during suite runs). A crashed
# render made fixtures red that never reproduced. scripts/bin/openscad reruns a run that died of a signal
# within 1 s; a normal failure, a late crash or three crashes in a row keep their exit code.
set -uo pipefail
S="$SCAD_MODELER_SCRIPTS/bin/openscad"
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
fail=0
# fake real openscad: crashes the first $CRASHES calls (counter file), then behaves as $MODE
cat > "$tmp/fake" <<'F'
#!/usr/bin/env bash
n=$(( $(cat "$COUNT" 2>/dev/null || echo 0) + 1 )); echo "$n" > "$COUNT"
[ "${LATE:-0}" = 1 ] && sleep 2
[ "$n" -le "$CRASHES" ] && kill -SEGV $$
[ "${MODE:-ok}" = fail ] && { echo "ERROR: parse" >&2; exit 1; }
echo "rendered $*"
F
chmod +x "$tmp/fake"
t() {  # $1 crashes, $2 mode, $3 late, $4 want rc, $5 want calls
    rm -f "$tmp/count"
    out=$(COUNT="$tmp/count" CRASHES=$1 MODE=$2 LATE=$3 OPENSCAD_REAL="$tmp/fake" "$S" -o x.stl x.scad 2>&1); rc=$?
    calls=$(cat "$tmp/count")
    [ "$rc" -eq "$4" ] && [ "$calls" -eq "$5" ] || { echo "crashes=$1 mode=$2 late=$3: rc $rc calls $calls, want rc $4 calls $5: $out" >&2; fail=1; }
}
t 1 ok 0 0 2      # one startup crash -> rerun -> success
t 2 ok 0 0 3      # two -> still success on the third
t 9 ok 0 139 3    # always crashes -> gives up after 3 with the signal's code
t 0 fail 0 1 1    # an ordinary error is never rerun
t 1 ok 1 139 1    # a crash after 1 s (could be a real render bug, output may be half written) -> not rerun
t 0 ok 0 0 1      # plain pass-through
# the arguments reach the real binary unchanged
out=$(COUNT="$tmp/count" CRASHES=0 OPENSCAD_REAL="$tmp/fake" "$S" -D 'a="b c"' -o y.stl y.scad 2>&1)
[ "$out" = 'rendered -D a="b c" -o y.stl y.scad' ] || { echo "args changed: $out" >&2; fail=1; }
# without OPENSCAD_REAL the shim finds the real openscad in PATH, skipping its own directory
PATH="$SCAD_MODELER_SCRIPTS/bin:$PATH" "$S" --version >/dev/null 2>&1 || { echo "shim did not find the real openscad" >&2; fail=1; }
# 2026-11-29 fork bomb: the semantic-mutant runner copies the skill, so two shims sat in PATH and each took
# the other for the real openscad (331 bash processes, fork failed). A shim never runs another shim.
mkdir -p "$tmp/copy/bin"; cp "$S" "$tmp/copy/bin/openscad"
out=$(PATH="$tmp/copy/bin:$SCAD_MODELER_SCRIPTS/bin:$PATH" perl -e 'alarm 20; exec @ARGV' "$tmp/copy/bin/openscad" --version 2>&1); rc=$?
[ "$rc" -eq 0 ] || { echo "two shims in PATH: rc $rc (142 = looped until the 20 s alarm): $(head -c 300 <<< "$out")" >&2; fail=1; }
out=$(PATH="$SCAD_MODELER_SCRIPTS/bin:$tmp/copy/bin:$PATH" perl -e 'alarm 20; exec @ARGV' "$S" --version 2>&1); rc=$?
[ "$rc" -eq 0 ] || { echo "two shims in PATH (other order): rc $rc" >&2; fail=1; }
# 2026-11-30 fork bomb (3019 bash processes): an OLDER shim copy without the marker or OPENSCAD_REAL export sat
# in PATH first (a profiling dir); it ran this shim, which took it for the real openscad. Any shim copy is skipped.
mkdir -p "$tmp/old/bin"; grep -v -e 'openscad-shim-marker' -e 'export OPENSCAD_REAL' "$S" > "$tmp/old/bin/openscad"; chmod +x "$tmp/old/bin/openscad"
# a loop here must not take the machine down: cap this subshell's processes and kill leftovers (alarm only stops the top one)
out=$( (ulimit -u $(( $(ps -A | wc -l) + 150 )) 2>/dev/null; env -u OPENSCAD_REAL PATH="$tmp/old/bin:$SCAD_MODELER_SCRIPTS/bin:$PATH" perl -e 'alarm 20; exec @ARGV' "$tmp/old/bin/openscad" --version) 2>&1); rc=$?
pkill -f "$tmp/old/bin/openscad" 2>/dev/null
[ "$rc" -eq 0 ] || { echo "old shim copy (no marker) first in PATH: rc $rc (142 = looped until the 20 s alarm): $(head -c 300 <<< "$out")" >&2; fail=1; }
[ -n "${SCAD_MUTANT_INNER:-}" ] && exit $fail
# wired: validate_scad.sh and run_all.sh put scripts/bin first, so every render goes through the shim
mkdir -p "$tmp/v"; printf '%s\n' '// EXPECTED_BBOX: [10, 10, 10]' 'cube(10);' > "$tmp/v/p.scad"
real=$(PATH=$(tr ':' '\n' <<< "$PATH" | grep -v "/scripts/bin$" | paste -sd: -) command -v openscad)
printf '#!/usr/bin/env bash\n[ -e "%s/crashed" ] || { touch "%s/crashed"; kill -SEGV $$; }\nexec "%s" "$@"\n' "$tmp" "$tmp" "$real" > "$tmp/crash_once"
chmod +x "$tmp/crash_once"
base=$(cd "$tmp/v" && bash "$SCAD_MODELER_SCRIPTS/validate_scad.sh" p.scad 2>&1 | grep CHECK_RESULT)
got=$(cd "$tmp/v" && OPENSCAD_REAL="$tmp/crash_once" bash "$SCAD_MODELER_SCRIPTS/validate_scad.sh" p.scad 2>&1); 
[ -e "$tmp/crashed" ] || { echo "validate_scad.sh did not call openscad through the shim" >&2; fail=1; }
[ "$(grep CHECK_RESULT <<< "$got")" = "$base" ] || { echo "a startup crash changed validate's verdict:" >&2; diff <(echo "$base") <(grep CHECK_RESULT <<< "$got") >&2; fail=1; }
grep -q 'scripts/bin' "$SCAD_MODELER_SCRIPTS/../tests/run_all.sh" || { echo "run_all.sh does not put scripts/bin in PATH" >&2; fail=1; }
exit $fail
