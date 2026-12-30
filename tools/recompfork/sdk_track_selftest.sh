set -e
HERE=$(cd "$(dirname "$0")" && pwd)
T=$(cygpath -m "$TEMP")/hod_sdk_track_selftest
rm -rf "$T"; mkdir -p "$T"; cd "$T"
g() { git -c user.name=t -c user.email=t@t "$@"; }
g init -q -b main up; cd up; echo base > a.txt; echo x > b.txt; g add .; g commit -qm base; g tag v1.0.0; cd ..
g clone -q up sdk; cd sdk; git remote rename origin upstream; g checkout -q -b sdk-newest v1.0.0
echo ours > ours.txt; g add .; g commit -qm "our patch"; cd ..
U=$(git -C up rev-parse v1.0.0)
printf '{"tag":"v1.0.0","upstream_commit":"%s","branch":"sdk-newest","game_check_cmd":null}\n' "$U" > pin.json
export HOD_SDK_TRACK_REPO="$T/sdk" HOD_SDK_TRACK_PIN="$T/pin.json" HOD_SDK_TRACK_REPORT="$T/report.txt" HOD_SDK_TRACK_FAKE_BUILD=ok
TR="$(cygpath -m "$HERE")/sdk_track.py"
ok=0; bad=0
check() { if [ "$2" = 1 ]; then ok=$((ok+1)); echo "ok   $1"; else bad=$((bad+1)); echo "FAIL $1"; fi; }
said() { case "$OUTPUT" in *"$1"*) echo 1;; *) echo 0;; esac; }
# track LABEL PIN BRANCH TEXT...: runs sdk_track.py; its output must hold every TEXT, and afterwards the pin is PIN, the
# SDK checkout stands on BRANCH with nothing left uncommitted
track() {
  echo "== $1"; label=$1; pin=$2; branch=$3; shift 3
  OUTPUT=$(py -3 -I "$TR" 2>&1) || true
  printf '%s\n' "$OUTPUT"
  for w in "$@"; do check "$label: says '$w'" "$(said "$w")"; done
  now=$(py -3 -I -c "import json; print(json.load(open('pin.json'))['tag'])" | tr -d '\r')
  check "$label: the pin is $pin (is $now)" "$([ "$now" = "$pin" ] && echo 1 || echo 0)"
  at=$(git -C sdk branch --show-current)
  check "$label: the SDK stands on $branch (is $at)" "$([ "$at" = "$branch" ] && echo 1 || echo 0)"
  check "$label: nothing uncommitted in the SDK" "$([ -z "$(git -C sdk status --short)" ] && echo 1 || echo 0)"
}
release() { g add -A .; g commit -qm "$1"; g tag "$1"; cd ..; }

track "1 up to date" v1.0.0 sdk-newest "the pinned v1.0.0 is the newest upstream release"
cd up; echo y > b.txt; g commit -qam v11; g tag v1.1.0; g tag v1.2.0-rc1; cd ..   # (a release candidate is no release)
track "2 clean newer release" v1.1.0 sdk-v1.1.0 "SDK pin MOVED v1.0.0 -> v1.1.0" "no new failures"
check "2 our commit sits on the new release" "$([ "$(git -C sdk log --format=%s -2 sdk-v1.1.0 | tr '\n' '|')" = "our patch|v11|" ] && echo 1 || echo 0)"
cd up; echo conflict > ours.txt; release v1.3.0
track "3 conflicting release" v1.1.0 sdk-v1.1.0 "FAILED (ours.txt)" "Kept the pin v1.1.0"
cd up; git rm -q ours.txt; release v1.4.0
export HOD_SDK_TRACK_FAKE_BUILD=sometest
track "4 test regression" v1.1.0 sdk-v1.1.0 "FAIL on it: sometest" "Kept the pin"
cd up; echo z > a.txt; release v1.5.0
export HOD_SDK_TRACK_FAKE_BUILD=raise
track "4b unexpected error" v1.1.0 sdk-v1.1.0 "the update STOPPED (OSError" "Kept the pin v1.1.0"
export HOD_SDK_TRACK_FAKE_BUILD=ok
cd up; echo w > a.txt; release v1.6.0
gc() { py -3 -I -c "import json,sys; d=json.load(open(sys.argv[1])); d['game_check_cmd']=['py','-3','-I','-c','import sys; sys.exit(%s)' % sys.argv[2]]; json.dump(d,open(sys.argv[1],'w'))" pin.json "$1"; }
gc 1
track "6 game check fails (T-recomp-fork-sdk-game-check)" v1.1.0 sdk-v1.1.0 "the game check" "FAILS on it" "Kept the pin v1.1.0"
check "6 the report file says so" "$(grep -q 'the game check' report.txt && echo 1 || echo 0)"
gc 0
track "7 game check passes" v1.6.0 sdk-v1.6.0 "SDK pin MOVED v1.1.0 -> v1.6.0" "game check passed"
git -C sdk remote set-url upstream "$T/nonexistent"
track "5 offline" v1.6.0 sdk-v1.6.0 "could not reach upstream"
echo "$ok passed, $bad failed"
[ $bad = 0 ]
