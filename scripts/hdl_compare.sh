#!/bin/bash
# Compare two hdl_snapshot outputs.
# Usage: scripts/hdl_compare.sh <snapshot A> <snapshot B>
# Files named with a random 32-hex hash (tests with random data) are skipped.
# Verilog: the base toVerilog writes reset assignments and sensitivity lists in
# an order that depends on Python's string hashing, so .v files are compared as
# sorted lines with the names inside "@(...)" sorted.
A=$1; B=$2
norm_v() {
    python3 -c '
import re, sys
def srt(m):
    return "@(" + ", ".join(sorted(x.strip() for x in m.group(1).split(","))) + ")"
for line in sorted(re.sub(r"@\(([^()]*(?:\[[^\]]*\][^()]*)*)\)", srt, l) for l in open(sys.argv[1])):
    sys.stdout.write(line)' "$1"
}
n=0; d=0
while read -r f; do
    n=$((n+1))
    if [ ! -f "$B/$f" ]; then echo "only in A: $f"; d=$((d+1)); continue; fi
    if [[ "$f" == *.v ]]; then cmp -s <(norm_v "$A/$f") <(norm_v "$B/$f"); else cmp -s "$A/$f" "$B/$f"; fi ||
        { echo "differs: $f"; d=$((d+1)); }
done < <(cd "$A" && find . -type f \( -name "*.vhd" -o -name "*.v" \) | grep -v -E '[0-9a-f]{32}' | sort)
m=$(cd "$B" && find . -type f \( -name "*.vhd" -o -name "*.v" \) | grep -v -E '[0-9a-f]{32}' | wc -l)
echo "compared $n files (B has $((m))), $d differ or missing"
