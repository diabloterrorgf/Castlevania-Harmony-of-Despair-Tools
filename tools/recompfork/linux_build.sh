#!/bin/bash
# OpenHoD on Linux, from an empty Ubuntu 24.04 to a linux-x64 build and its tests (docs/research/LINUX_BUILD.md).
# Written for WSL2 on this PC: the sources and the player's game files come from the Windows checkout, everything is built
# in Ubuntu's own file system. Normal priority. Never starts the game.
#
# usage: bash tools/recompfork/linux_build.sh STEP...       (as root)      e.g. from PowerShell:
#   wsl.exe -d Ubuntu-24.04 -u root -- bash "/mnt/c/<checkout>/tools/recompfork/linux_build.sh" sources game
#   packages   apt packages and Clang 22 (Ubuntu's sources and apt.llvm.org; the only step that needs the network)
#   sources    clones HoD Tools, the fork, the SDK with its submodules, GameNetworkingSockets and protobuf, or brings
#              the clones to the branches' newest commits
#   libs       OpenSSL's libcrypto, then protobuf and GameNetworkingSockets
#   sdk        the ReXGlue SDK at the fork's pin
#   game       codegen, the game and its modules, installed to $HOD_LINUX/recomps/hodfork/game_linux
#   helpers    the tools' own programs (hodxex, hodluac, hodwasmprep, wamrc): tools/build_linux_helpers.sh
#   package    HoD Tools for Linux as a player gets it: compiled (Nuitka), then tools/make_linux_package.py -> $HOD_LINUX/dist/linux
#   deck       PRIVATE, with the player's own game files, for their own Steam Deck: tools/make_deck_package.py -> $HOD_LINUX/dist/private
#   tests      the fork's suites and the Mod Loader's Linux tests
#   all        everything above but package and deck
# Environment: HOD_WIN (the Windows checkout, default: the one this script is in), HOD_LINUX (default /root/hod),
#   TOOLS_BRANCH (default main), FORK_BRANCH (default sdk-newest), JOBS (default 4: about 1.5 GB of memory each)
set -e
HOD_WIN=${HOD_WIN:-$(cd "$(dirname "$0")/../.." && pwd)}
HOD_LINUX=${HOD_LINUX:-/root/hod}
TOOLS_BRANCH=${TOOLS_BRANCH:-main}
FORK_BRANCH=${FORK_BRANCH:-sdk-newest}
JOBS=${JOBS:-4}
LLVM=22
WF="$HOD_WIN/recomps/hodfork"
X="$HOD_LINUX/recomps/hodfork"
FORK="$X/HarmonyRecomp-sdk"
export CMAKE_BUILD_PARALLEL_LEVEL=$JOBS
cd /   # (started from a Windows worktree, git would read its .git file, which names a Windows path)

packages() {
  export DEBIAN_FRONTEND=noninteractive
  apt-get update -q
  apt-get install -y -q g++-13 libstdc++-13-dev cmake ninja-build build-essential git curl unzip zip autoconf automake \
    libtool python3-venv python3-dev python3-numpy python3-pil xz-utils pkg-config perl ca-certificates gpg libgtk-3-dev \
    libx11-xcb-dev libxss-dev libxtst-dev libwayland-dev libwayland-bin wayland-protocols libxkbcommon-dev libdecor-0-dev \
    libasound2-dev libpulse-dev libpipewire-0.3-dev libudev-dev libdbus-1-dev libvulkan1 mesa-vulkan-drivers vulkan-tools
  install -d /etc/apt/keyrings
  curl -fsSL https://apt.llvm.org/llvm-snapshot.gpg.key | gpg --dearmor --yes -o /etc/apt/keyrings/llvm.gpg
  echo "deb [signed-by=/etc/apt/keyrings/llvm.gpg] https://apt.llvm.org/noble/ llvm-toolchain-noble-$LLVM main" \
    > /etc/apt/sources.list.d/llvm.list
  apt-get update -q
  apt-get install -y -q clang-$LLVM lld-$LLVM llvm-$LLVM llvm-20-dev libpolly-20-dev zlib1g-dev libzstd-dev   # (from llvm-20-dev on: wamrc)
  apt-get install -y -q patchelf python3-capstone python3-pefile   # (package)
  for t in clang clang++ lld ld.lld llvm-ar llvm-ranlib; do ln -sf /usr/bin/$t-$LLVM /usr/local/bin/$t; done
}

newest() {   # REPOSITORY FOLDER BRANCH [clone options]
  local from="file://$1" to="$2" branch="$3"; shift 3
  if [ -d "$to/.git" ]; then
    git -C "$to" fetch -q "$@" "$from" "$branch" && git -C "$to" reset -q --hard FETCH_HEAD
  else
    git clone -q "$@" --single-branch -b "$branch" "$from" "$to"
  fi
  git -C "$to" log --oneline -1
}

sources() {
  git config --global safe.directory '*'
  git config --global protocol.file.allow always
  git config --global advice.detachedHead false
  newest "$HOD_WIN" "$HOD_LINUX" "$TOOLS_BRANCH" --depth 1
  mkdir -p "$X"
  newest "$WF/HarmonyRecomp" "$FORK" "$FORK_BRANCH"
  git -C "$FORK" fetch -q --tags "file://$WF/HarmonyRecomp" +refs/heads/upstream:refs/heads/upstream   # (for openhod.json)
  local pin; pin=$(tr -d '\r' < "$FORK/sdk-pin.txt" | sed -n 's/^commit=//p')
  [ -d "$X/rexglue-sdk/.git" ] || git clone -q --no-checkout "file://$WF/rexglue-sdk" "$X/rexglue-sdk"
  cd "$X/rexglue-sdk"
  git cat-file -e "$pin" 2>/dev/null || git fetch -q origin "$pin"
  git checkout -q "$pin"
  git submodule init -q
  for p in $(git config --file .gitmodules --get-regexp path | awk '{print $2}'); do   # (from this PC, not the network)
    git config "submodule.$p.url" "file://$WF/rexglue-sdk/.git/modules/$p"
  done
  git submodule update -q
  for n in gns protobuf; do
    [ -d "$X/$n/.git" ] || { git clone -q "file://$WF/$n" "$X/$n"; git -C "$X/$n" checkout -q "$(git -C "$WF/$n" rev-parse HEAD)"; }
  done
}

libs() {
  local out="$X/openssl-out/linux-x64"
  if [ ! -f "$out/lib/libcrypto.a" ]; then
    local b; b=$(mktemp -d)
    tar xzf "$WF/downloads/openssl-3.5.10/openssl-3.5.10.tar.gz" -C "$b"
    (cd "$b/openssl-3.5.10"
     perl Configure linux-x86_64 no-shared no-tests no-apps no-docs no-module no-dso no-engine -fPIC --prefix=/openssl --openssldir=/openssl
     make -j"$JOBS" build_generated libcrypto.a
     mkdir -p "$out/lib"; cp -r include "$out/"; cp libcrypto.a "$out/lib/")
    rm -rf "$b"
  fi
  # (again when they still name the folder they were built in: such a game gets no stamp)
  local gns="$X/gns-out/linux-x64/lib"
  [ -d "$gns" ] && ! grep -qsF "$X/" "$gns"/*.a || python3 -I "$HOD_LINUX/tools/recompfork/build_gns.py" --target linux-x64
}

sdk() {
  cd "$X/rexglue-sdk"
  cmake --preset linux-amd64
  cmake --build --preset linux-amd64-release -j "$JOBS"
  cmake --install out/build/linux-amd64 --config Release --prefix "$X/sdk-gfx/linux-amd64"
  python3 -I "$HOD_LINUX/tools/recompfork/sdk_track.py" --write-stamp "$X/sdk-gfx/linux-amd64"
}

game() {   # (the player's own files: the game's package, its title update and DLC, and the DLC as the game unpacks it)
  mkdir -p "$X/game/user"
  [ -d "$FORK/game" ] || cp -r "$WF/HarmonyRecomp/game" "$FORK/"
  [ -d "$FORK/dlc" ] || cp -r "$WF/HarmonyRecomp/dlc" "$FORK/"
  [ -d "$X/game/user/0000000000000000" ] || cp -r "$WF/game/user/0000000000000000" "$X/game/user/"
  steam_library
  cd "$HOD_LINUX"
  python3 -I tools/recompfork/build_fork.py --target linux-x64 --install-to "$X/game_linux" --jobs "$JOBS"
}

export HOD_WIN THIRDPARTY="$HOD_WIN/external/rexglue-sdk/thirdparty" WAMR="$HOD_WIN/work/wamr_src_2.4.6/wasm-micro-runtime-WAMR-2.4.6" JOBS

helpers() {
  bash "$HOD_LINUX/tools/build_linux_helpers.sh"
}

steam_library() {   # (Valve's libsteam_api.so, for ship_steam.py and the package)
  [ -f "$HOD_WIN/steamworks_sdk_165.zip" ] || return 0
  mkdir -p "$HOD_LINUX/tools/modloader/loader_data/steam"
  unzip -p "$HOD_WIN/steamworks_sdk_165.zip" sdk/redistributable_bin/linux64/libsteam_api.so \
    > "$HOD_LINUX/tools/modloader/loader_data/steam/libsteam_api.so"
}

nuitka() {   # (the Windows checkout's copy, plain Python and C: Ubuntu 24.04's own is too old for its Python 3.12)
  local from="$HOD_WIN/.venv/Lib/site-packages" to="/usr/local/lib/python3.12/dist-packages"
  [ -d "$from/nuitka" ] || { echo "no Nuitka in $from (the Windows tools' build environment)" >&2; exit 1; }
  local now; now=$(basename "$from"/nuitka-*.dist-info)
  [ -d "$to/$now" ] && return
  rm -rf "$to"/nuitka "$to"/nuitka-*.dist-info
  cp -r "$from/nuitka" "$from/$now" "$to/"
}

package() {
  steam_library
  nuitka
  cd "$HOD_LINUX"
  CC=clang python3 -I tools/build_exe.py --jobs "$JOBS"
  python3 -I tools/make_linux_package.py
}

deck() {   # (PRIVATE: the player's own game files inside, for their own Steam Deck; needs game and package first)
  cd "$HOD_LINUX"
  python3 -I tools/make_deck_package.py
}

tests() {
  cd "$HOD_LINUX"
  local bad=0
  python3 -I tools/modloader/test_linux_start.py || bad=1
  python3 -I tools/modloader/test_linux_start_game.py || bad=1
  python3 -I tools/recompfork/run_tests_linux.py --jobs "$JOBS" || bad=1
  return $bad
}

[ $# -gt 0 ] || { sed -n '2,/^set -e/p' "$0" | grep '^#' ; exit 2; }
[ "$1" = all ] && set -- packages sources libs sdk game helpers tests
for step in "$@"; do
  case $step in packages|sources|libs|sdk|game|helpers|package|deck|tests) ;; *) echo "no step $step" >&2; exit 2;; esac
  echo "== $step"; t=$(date +%s); "$step"; echo "== $step done in $(( $(date +%s) - t )) s"
done
