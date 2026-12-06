#!/bin/sh
# C2: builds and runs every WASM suite on both tiers (run_aot.sh); one summary block per suite.
#   sh run_aot_all.sh [suite ...]
cd "$(dirname "$0")" || exit 1
D=$(cygpath -w "$PWD")
suites="$*"
[ -z "$suites" ] && suites="api game char store events rules timers data loader budget deferred state debug wasm timing"
cmd //c "$D\\..\\..\\..\\..\\tools\\hodproxy\\behaviour\\wamr\\build_wamr.cmd" > /dev/null 2>&1 || { echo "build_wamr failed"; exit 1; }
for s in $suites; do
  echo "=== $s"
  cmd //c "$D\\build_$s.cmd" 2>&1 | grep -i " error" | head -3
  cmd //c "$D\\build_aot.cmd" $s nowamr 2>&1 | grep -i " error\|undefined" | head -3
  sh run_aot.sh $s
done
