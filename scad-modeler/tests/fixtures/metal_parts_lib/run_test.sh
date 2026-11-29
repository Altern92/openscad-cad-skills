#!/usr/bin/env bash
# references/metal_parts.scad (P56): standard parts render at their table size (6204 = 47 x 47 x 14, IPE 200
# section area = British Steel's 28.4 cm2), an unknown designation or a missing / out-of-band value is an OpenSCAD
# assert, and every table has a dated source with a cross-check (provenance self-check on the echoed tables).
# Negative cases: a copy with 6204 OD corrupted to 46 must fail the size check, a copy with an undated source
# must fail the provenance check.
set -uo pipefail
ref="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)/references"
t=$(mktemp -d); trap 'rm -rf "$t"' EXIT
cp -RL "$ref" "$t/good"
ext() { python3 -c "import trimesh,sys; m=trimesh.load(sys.argv[1]); print(' '.join(f'{v:.2f}' for v in m.extents))" "$1"; }
render() { local lib=$1 o=$2; shift 2; openscad -q "$@" -o "$t/$o.stl" "$lib/metal_parts.scad" > "$t/$o.log" 2>&1; }
fail=0
# ok LIB NAME "extents" [-D ...]: renders and has exactly these extents (returns 1 on mismatch, so callers can expect it)
ok() { local lib=$1 n=$2 want=$3; shift 3; render "$lib" "$n" "$@" || { echo "$n: render failed: $(tail -3 "$t/$n.log")"; return 1; }
       local e; e=$(ext "$t/$n.stl"); [ "$e" = "$want" ] || { echo "$n: extents $e, want $want"; return 1; }; }
bad() { local n=$1 msg=$2; shift 2; if render "$t/good" "$n" "$@"; then echo "$n: rendered, expected an assert"; fail=1; return; fi
        grep -qF "$msg" "$t/$n.log" || { echo "$n: missing '$msg': $(tail -3 "$t/$n.log")"; fail=1; }; }
selfcheck() {   # provenance + field checks on the tables as OpenSCAD itself evaluates them
  openscad -D 'PART="_dump"' -o "$t/dump.echo" "$1/metal_parts.scad" > /dev/null 2>&1 || { echo "dump failed"; return 1; }
  python3 - "$t/dump.echo" <<'PY'
import json, re, sys
fams = [json.loads(l[6:]) for l in open(sys.argv[1]) if l.startswith("ECHO: ")]
err = []
for want in ["ISO 4762", "ISO 4032", "ISO 7089", "Deep groove", "DIN 6885", "IPE", "EN 10219"]:
    if not any(f[0].startswith(want) for f in fams): err.append(f"family {want} missing")
for name, src, fields, rows in fams:
    if not re.search(r"read 20\d\d-\d\d-\d\d", src) or "Cross-check:" not in src:
        err.append(f"{name}: _source lacks 'read YYYY-MM-DD' or 'Cross-check:'")
    keys = [r[0] for r in rows]
    if len(set(keys)) != len(keys): err.append(f"{name}: duplicate designation")
    for r in rows:
        if len(r) != len(fields) or not isinstance(r[0], str) or not all(isinstance(v, (int, float)) and v > 0 for v in r[1:]):
            err.append(f"{name}: bad row {r}"); continue
        v = dict(zip(fields, r)); k = r[0]
        if fields[0] == "size" and float(k[1:]) != v.get("d", float(k[1:])): err.append(f"{name} {k}: d != size")
        if "dk" in v and not (v["s"] < v["d"] < v["dk"] and v["k"] == v["d"]): err.append(f"{name} {k}: head geometry")
        if "m" in v and not (v["m"] < v["d"] < v["s"]): err.append(f"{name} {k}: nut geometry")
        if "d2" in v and not (float(k[1:]) < v["d1"] < v["d2"]): err.append(f"{name} {k}: washer geometry")
        if "D" in v and not (v["d"] == ([10, 12, 15, 17] + [5 * i for i in range(4, 11)])[int(k[2:])] and v["d"] < v["D"]):
            err.append(f"{name} {k}: bore does not follow the designation")
        if "tf" in v and not (v["h"] == int(k[3:]) and 2 * v["tf"] + 2 * v["r"] < v["h"] and v["tw"] < v["b"]):
            err.append(f"{name} {k}: section geometry")
        if "t1" in v and not (v["lo"] < v["hi"] and v["t1"] < v["h"] and k == f"{r[1]}-{r[2]}"): err.append(f"{name} {k}: key row")
    if fields[1] == "lo" and any(a[2] != b[1] for a, b in zip(rows, rows[1:])): err.append(f"{name}: shaft ranges not contiguous")
print("\n".join(err) if err else f"provenance ok: {len(fams)} families, {sum(len(f[3]) for f in fams)} rows")
sys.exit(1 if err else 0)
PY
}
G="$t/good"
ok "$G" bolt   "13.00 13.00 38.00" -D 'PART="bolt"' -D 'S="M8"' -D L=30 || fail=1
ok "$G" nut    "15.01 13.00 6.80"  -D 'PART="nut"' -D 'S="M8"' || fail=1
ok "$G" washer "16.00 16.00 1.60"  -D 'PART="washer"' -D 'S="M8"' || fail=1
ok "$G" b6204  "47.00 47.00 14.00" -D 'PART="bearing"' -D 'S="6204"' || fail=1
ok "$G" b6000  "26.00 26.00 8.00"  -D 'PART="bearing"' -D 'S="6000"' || fail=1
ok "$G" key25  "8.00 7.00 20.00"   -D 'PART="key"' -D D=25 -D L=20 || fail=1
ok "$G" hub25  "8.00 15.80 10.00"  -D 'PART="hub_cut"' -D D=25 || fail=1
ok "$G" ipe200 "100.00 200.00 100.00" -D 'PART="ipe"' -D 'S="IPE200"' || fail=1
ok "$G" rhs40  "40.00 40.00 50.00" -D 'PART="rhs"' -D RO=6 || fail=1
# IPE 200 area incl. root fillets: British Steel datasheet 28.4 cm2 (independent of the h/b/tw/tf/r columns used)
python3 -c "import trimesh,sys; a=trimesh.load(sys.argv[1]).volume/100/100; sys.exit(0 if abs(a-28.4)<=0.3 else print(f'ipe200 area {a:.2f} cm2, want 28.4'))" "$t/ipe200.stl" || fail=1
# shaft keyway: removed volume = 20 mm x the circle segment above y = d/2 - t1 = 8.5 over b = 8 (30.3 mm2 -> 605 mm3);
# the shaft is a circumscribed 48-gon of area 48 R^2 tan(3.75 deg)
render "$G" shaft25 -D 'PART="shaft"' -D D=25 && python3 -c "
import trimesh,sys,math; v=trimesh.load(sys.argv[1]).volume; cut=48*12.5**2*math.tan(math.pi/48)*40-v
sys.exit(0 if 595<cut<615 else print(f'shaft25 keyway volume {cut:.0f} mm3, want 595..615'))" "$t/shaft25.stl" || fail=1
bad unk_bearing 'unknown designation "6299"' -D 'PART="bearing"' -D 'S="6299"'
bad unk_bolt    'unknown designation "M7"'   -D 'PART="bolt"' -D 'S="M7"' -D L=20
bad unk_ipe     'unknown designation "IPE80"' -D 'PART="ipe"' -D 'S="IPE80"'
bad no_len      'length L is required'       -D 'PART="bolt"' -D 'S="M8"'
bad key_small   'shaft d = 5 outside the table' -D 'PART="key"' -D D=5 -D L=3
bad rhs_no_ro   'external corner radius ro'  -D 'PART="rhs"'
bad rhs_band    'outside EN 10219-2 Table 3 band 4.8..7.2' -D 'PART="rhs"' -D RO=4
selfcheck "$G" || fail=1
# negative cases: the same checks must go red on a corrupted copy
cp -RL "$ref" "$t/od46"; sed -i.bak 's/\["6204", 20, 47, 14, 1\]/["6204", 20, 46, 14, 1]/' "$t/od46/metal_parts.scad"
if ok "$t/od46" neg_od "47.00 47.00 14.00" -D 'PART="bearing"' -D 'S="6204"' > /dev/null; then echo "negative: 6204 OD 46 passed the size check"; fail=1; fi
cp -RL "$ref" "$t/nodate"; sed -i.bak 's/oss.nsk.com\/<designation>-dgbb-sr.html (6000-6010, 6200-6210), read 2026-11-29/oss.nsk.com/' "$t/nodate/metal_parts.scad"
if selfcheck "$t/nodate" > /dev/null; then echo "negative: undated bearing source passed the provenance check"; fail=1; fi
exit $fail
