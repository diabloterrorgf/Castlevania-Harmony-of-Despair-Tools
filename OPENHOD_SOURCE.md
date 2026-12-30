# The source of OpenHoD

This repository holds the source of the HoD Tools and of **OpenHoD**, the game they build and start. Every release has a tag; the source under that
tag is the source of exactly that release's programs. To play you need none of this: take the download of the release.

| Folder | What it is | License |
| --- | --- | --- |
| `recomps/hodfork/HarmonyRecomp-sdk` | OpenHoD: our fork of HarmonyRecomp | `README.md` there, "License" |
| `recomps/hodfork/rexglue-sdk` | our changed copy of the ReXGlue SDK: the runtime and the translator (`rexglue`) | BSD 3-Clause; the translator as a whole GPL 2 or later (`src/rexglue/NOTICE`) |
| `recomps/hodfork/rexglue-sdk/thirdparty` | the libraries it uses, FFmpeg and libmspack (LGPL 2.1) among them, as submodules | each its own |
| `recomps/hodfork/gns`, `recomps/hodfork/protobuf` | GameNetworkingSockets and Protocol Buffers, as submodules; our changes to the first are in `tools/recompfork/patches` | BSD 3-Clause |
| `tools/recompfork` | the scripts that build all of it, the Android app and the package's build kit | GPL 3 or later |
| everything else | the HoD Tools | GPL 3 or later (`NOTICE.md`) |

A release also has `OpenHoD-source-<version>.zip`: the same files with the submodules' files in their places, so that nothing has to be fetched from
anywhere else.

**There is no code and no data of the game to read here.** Where our source changes one of the game's functions, it names the game's lines instead of
holding them, and your own game fills them in when you build (`recomps/hodfork/HarmonyRecomp-sdk/README.md`, "The game's code"). After that don't
share those folders: they hold parts of the game then. More than a hundred files that quote the game's lines, follow its functions step by step or hold words of its program are
here only locked: your own translated game opens them (`scripts/game_copies_locked.txt` here and in OpenHoD's folder). Some are the tools': the older
HoD proxy, the Enemy Maker's preview and enemies with a module of their own can be built from this source only after step 6 below.

## Building it on Windows

You need Windows 10 or 11 (x86-64), git, Python 3.12 or newer, the Visual Studio 2022 Build Tools (C++ part, with its CMake and Ninja), Clang 22.1.8
([LLVM's release page](https://github.com/llvm/llvm-project/releases), the archive for `x86_64-pc-windows-msvc`), your own package of the game and
title update 2 for it. Allow 10 GB beside those programs; it took us 20 minutes on a fast PC, a slow one needs hours.

1. Get the source: `git clone --recursive <address of this repository>`, then `git checkout <tag>` and `git submodule update --init --recursive`;
   or unpack `OpenHoD-source-<version>.zip`. Use a short path without spaces.
2. Unpack Clang into `toolchain\clang+llvm-22.1.8-x86_64-pc-windows-msvc`.
3. Open the "x64 Native Tools Command Prompt for VS 2022" in the source's folder and put Clang first:
   `set PATH=%CD%\toolchain\clang+llvm-22.1.8-x86_64-pc-windows-msvc\bin;%PATH%`
4. The network library: `py -3 tools\recompfork\build_gns.py`
5. Your files: the game's package into `recomps\hodfork\HarmonyRecomp-sdk\game`, title update 2 and your DLC packages into
   `recomps\hodfork\HarmonyRecomp-sdk\dlc`.
6. The SDK, the translation and the game: `py -3 recomps\hodfork\HarmonyRecomp-sdk\scripts\build.py`

The game is then in `recomps\hodfork\HarmonyRecomp-sdk\out\build\win-amd64-release`. `--sdk-only` stops after the SDK and the translator, which needs
none of the game's files.

The Android app is built by `tools/recompfork/android_app.py`, the build kit inside the HoD Tools' package by `tools/recompfork/pc_kit.py`; the start of
each file says how.

## What is left out

Our work notes and test records, our tools for them, the mods of other people, GNU's ready-made assembler programs and two processor manuals that the
original SDK's repository has beside its tests (the SDK is then built without its own tests), and the game's code as said above. What little this copy of the SDK has
that the one behind the release's programs had not is said in `recomps/hodfork/rexglue-sdk/PUBLISHED_CHANGES.txt`.
