# Loaded by noninteractive Bash before a script; descendants still inherit the hook.
if [ -n "${SCAD_PARITY_SKIP_BASH:-}" ]; then
    unset SCAD_PARITY_SKIP_BASH
elif [ "${0##*/}" = validate_scad.sh ]; then
    "$SCAD_PARITY_PYTHON" "$SCAD_PARITY_RECORDER" _shell "$0" "$@"
    exit $?
fi
