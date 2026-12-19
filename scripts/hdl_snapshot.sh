#!/bin/bash
# Run the conversion suites on a copy of the working tree and keep the generated HDL.
# Usage: scripts/hdl_snapshot.sh <outdir>          (working tree)
#        SNAP_REV=<commit> scripts/hdl_snapshot.sh <outdir>   (a commit)
# <outdir>/{off,on}/{general,numeric,toVHDL}/*.vhd  (ghdl, generics off / on; general runs serially:
#                                                   its tests share bench names in one folder)
# <outdir>/verilog/general/*.v                     (iverilog, run serially)
# <outdir>/counts.txt                              (pytest summary line per run)
set -u
export PYTHONHASHSEED=0   # stable set order in the generated HDL
OUT=$(cd "$(dirname "$1")" && pwd -P)/$(basename "$1")
REPO=$(cd "$(dirname "$0")/.." && pwd)
rm -rf "$OUT"; mkdir -p "$OUT"
copy_tree() {  # $1: destination; tracked + new (not ignored) files of myhdl/, as in the working tree
    mkdir -p "$1"
    if [ -n "${SNAP_REV:-}" ]; then (cd "$REPO" && git --no-optional-locks archive "$SNAP_REV" myhdl) | tar -xf - -C "$1"; return; fi
    (cd "$REPO" && { git ls-files myhdl; git ls-files -o --exclude-standard myhdl -- '*.py'; } |
        sort -u | while read -r f; do [ -f "$f" ] && echo "$f"; done | tar -cf - -T -) | tar -xf - -C "$1"
}
collect() {  # $1: test dir, $2: extension, $3: destination
    mkdir -p "$3"
    (cd "$1" && find . -name "*.$2" -not -path "*/work_*" | sort | while read -r f; do
        d="$3/$(dirname "$f")"; mkdir -p "$d"; grep -v -E '^(--|//) Date: ' "$f" > "$d/$(basename "$f")"; done)
}
run() {  # $1: label, $2: mode, $3: suite dir, $4..: pytest args
    label=$1; mode=$2; suite=$3; shift 3
    # temp copies next to <outdir>: pytest's rootdir breaks under macOS's /var -> /private/var link
    T=$(cd "$(mktemp -d "$(dirname "$OUT")/snap.XXXXXX")" && pwd -P); copy_tree "$T"
    plug=""; [ "$mode" = on ] && plug="-p force_generics"
    (cd "$T/myhdl/test/conversion/$suite" && PYTHONPATH="$T:$REPO/scripts" python -m pytest \
        --rootdir="$T" -p no:cacheprovider $plug -q --no-header "$@" > "$T/log.txt" 2>&1)
    echo "$label $mode $suite: $(tail -1 "$T/log.txt")" >> "$OUT/counts.txt"
    if [ "$label" = verilog ]; then collect "$T/myhdl/test/conversion/$suite" v "$OUT/verilog/$suite"
    else collect "$T/myhdl/test/conversion/$suite" vhd "$OUT/$mode/$suite"; fi
    cp "$T/log.txt" "$OUT/log_${label}_${mode}_${suite}.txt"; rm -rf "$T"
}
for mode in off on; do
    run vhdl $mode general --sim ghdl &
    run vhdl $mode numeric --sim ghdl -n 8 &
    run vhdl $mode toVHDL test_widths.py &
done
run verilog off general --sim iverilog &
wait
sort "$OUT/counts.txt"
