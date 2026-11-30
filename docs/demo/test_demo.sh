#!/usr/bin/env bash
# CI-safe check of the static demo page (no OpenSCAD needed): docs/index.html references only files that
# exist, assets stay under the size limits, the excerpts build_demo.sh writes are present, the counts match
# README.md, scripts come only from a pinned CDN and no machine path leaked into an asset.
# Then the negative cases: the same check on a copy with one asset deleted, one oversized and one stale
# count must FAIL, else this test is broken.
# Usage: bash docs/demo/test_demo.sh            exit 0 = page OK and every negative case caught
#        bash docs/demo/test_demo.sh --check DIR   check one docs/ copy (used by the negative cases)
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$HERE/../.." && pwd)"
MAX_ASSET=$((2 * 1024 * 1024))    # 2 MB per file
MAX_TOTAL=$((5 * 1024 * 1024))    # 5 MB for the whole page

check() {  # $1 = a docs/ directory; README.md is read from the repo or $1/../README.md
    local docs="$1" page="$1/index.html" readme="${2:-$REPO/README.md}" bad=0 ref f n total=0
    [ -f "$page" ] || { echo "FAIL: no $page"; return 1; }
    for ref in $(grep -oE '(src|href)="[^"#:]+"' "$page" | sed -E 's/^(src|href)="//; s/"$//' | sort -u); do
        [ -f "$docs/$ref" ] || { echo "FAIL: index.html references missing file $ref"; bad=1; }
    done
    for f in "$docs"/demo/assets/*; do
        n=$(wc -c < "$f"); total=$((total + n))
        [ "$n" -le "$MAX_ASSET" ] || { echo "FAIL: $(basename "$f") is $n bytes > $MAX_ASSET"; bad=1; }
        [ "$n" -gt 0 ] || { echo "FAIL: $(basename "$f") is empty"; bad=1; }
    done
    [ "$total" -le "$MAX_TOTAL" ] || { echo "FAIL: assets total $total bytes > $MAX_TOTAL"; bad=1; }
    if grep -rlE '/Users/|/home/[a-z]|/private/var/' "$docs/demo/assets" "$page" 2>/dev/null | grep -q .; then
        echo "FAIL: a machine path leaked into the page or its assets"; bad=1
    fi
    grep -q 'CHECK_RESULT mechanics=FAIL' "$page" || { echo "FAIL: FAIL excerpt missing (run build_demo.sh)"; bad=1; }
    grep -q 'All executed checks passed' "$page" || { echo "FAIL: PASS excerpt missing (run build_demo.sh)"; bad=1; }
    grep -q 'PASS: spur:' "$page" || { echo "FAIL: drawing excerpt missing (run build_demo.sh)"; bad=1; }
    for pat in '[0-9]+ tests' '[0-9]+ semantic mutants'; do
        n=$(grep -m1 -oE "$pat" "$readme")
        grep -q "$n" "$page" || { echo "FAIL: README says '$n', the page does not"; bad=1; }
    done
    if grep -oE '(src|href|"three[^"]*"): *"?https?://[^"]+' "$page" | grep -E '\.js' | grep -vq 'cdn.jsdelivr.net/npm/three@0\.160\.0/'; then
        echo "FAIL: a script loads from somewhere other than the pinned three@0.160.0 CDN"; bad=1
    fi
    grep -qiE 'googletagmanager|google-analytics|gtag\(|plausible|matomo' "$page" && { echo "FAIL: tracker found"; bad=1; }
    return $bad
}

if [ "${1:-}" = "--check" ]; then check "$2" "${3:-}"; exit; fi

rc=0
check "$REPO/docs" && echo "OK: docs/index.html, $(ls "$REPO/docs/demo/assets" | wc -l | tr -d ' ') assets" || rc=1

# Negative cases on throwaway copies of docs/index.html + docs/demo/assets.
neg() {  # $1 = name, $2 = shell snippet that breaks the copy in $T
    local T; T="$(mktemp -d)"; mkdir -p "$T/demo"; cp "$REPO/docs/index.html" "$T/"; cp -R "$REPO/docs/demo/assets" "$T/demo/"
    cp "$REPO/README.md" "$T/README.md"
    (cd "$T" && eval "$2")
    if check "$T" "$T/README.md" > /dev/null; then echo "FAIL: negative case '$1' passed the check"; rc=1
    else echo "OK: negative case '$1' caught"; fi
    rm -rf "$T"
}
neg "missing asset" 'rm demo/assets/spur.stl'
neg "oversized asset" 'head -c 2200000 /dev/zero > demo/assets/pinion.stl'
neg "stale count" 'sed -i.b -E "s/[0-9]+ semantic mutants/999 semantic mutants/" README.md'
neg "unpinned CDN" 'sed -i.b "s#three@0.160.0/build#three/build#" index.html'
exit $rc
