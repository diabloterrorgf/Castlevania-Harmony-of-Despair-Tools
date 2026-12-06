#!/bin/sh
# C2 (dev AOT tier): runs a suite on wasm3 (test_bh_<s>.exe), on the AOT build without the flag, then with
# HOD_WASM_AOT_DIR: a dump pass, make_aot.py, and the AOT pass. Prints each run's last line and the AOT log lines.
#   sh run_aot.sh <suite>
s="$1"
cd "$(dirname "$0")" || exit 1
dir="out/aot_$s"
rm -rf "$dir"; mkdir -p "$dir"
win=$(cygpath -w "$PWD/$dir")
./out/test_bh_$s.exe > "out/r_${s}_w3.txt" 2>&1; echo "wasm3         : $(tail -1 out/r_${s}_w3.txt)"
./out/test_bh_${s}_aot.exe > "out/r_${s}_a0.txt" 2>&1; echo "aot, no flag  : $(tail -1 out/r_${s}_a0.txt)"
HOD_WASM_AOT_DIR="$win" ./out/test_bh_${s}_aot.exe > "out/r_${s}_a1.txt" 2>&1; echo "aot, dump     : $(tail -1 out/r_${s}_a1.txt)"
py -3 ../../../../tools/hodproxy/behaviour/wamr/make_aot.py "$win" | tail -1
HOD_WASM_AOT_DIR="$win" ./out/test_bh_${s}_aot.exe > "out/r_${s}_a2.txt" 2>&1; echo "aot, compiled : $(tail -1 out/r_${s}_a2.txt)"
echo "compiled-tier loads: $(grep -c "^.aot. .*compiled tier" out/r_${s}_a2.txt)  fallbacks: $(grep -c "^.aot. .*runs on wasm3" out/r_${s}_a2.txt)"
grep "^.aot. .*runs on wasm3" "out/r_${s}_a2.txt" | sort | uniq -c | head
grep "^FAIL" "out/r_${s}_a2.txt" | head -20
