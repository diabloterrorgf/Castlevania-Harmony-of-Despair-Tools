# Behaviour engine test harness

Offline tests of the HoD proxy's behaviour engine (Lua and WebAssembly front ends, the game bridge on a mock guest,
rules, events, characters ...). Moved here from the gitignored `work/behaviour_dev` on 2026-12-06 so a fresh clone can
build and run them. No game and no test lock are needed.

## What it needs

| Part | Where | Tracked |
|---|---|---|
| Test sources (`test_bh_*.cpp`, `test_bh_game_*.inc` incl. the fixed solid mock and the music context, `test_charhost.cpp`), WebAssembly test modules (`wasm_test/*.c`), `golden/` | here | yes |
| Build scripts `build_*.cmd`, `run_all.ps1`, `check_*.ps1`, dev drivers `bh_*.py` | here | yes |
| Patched Lua 5.4.9 (MIT) and wasm3 (MIT), as C, with licence files | `tools/hodproxy/behaviour/lua`, `.../wasm3` (flags: `.../vendor/flags.txt`) | yes (not fetched: small, patched, and the pristine sources are only needed to regenerate them with `.../vendor/apply_*.py`) |
| The engine and game headers under test | `tools/hodproxy/**` | yes |
| LLVM/clang 20.1.8 | `toolchain/clang+llvm-20.1.8-x86_64-pc-windows-msvc` | no: `python -I fetch_toolchain.py` (pinned sha256) |
| Visual Studio C++ build tools | found by `tools/vsenv.cmd` | no: install "Desktop development with C++" |
| Build outputs | `out/` | no (gitignored) |

## Run

```
powershell -File tools\hodproxy\tests\harness\run_all.ps1          # builds and runs the 22 suites; exit code = suites failed
powershell -File tools\hodproxy\tests\harness\run_all.ps1 -NoBuild
```

Run a single suite from this folder: `build_<name>.cmd`, then `out\test_bh_<name>.exe`. Suites not in `run_all`
(martial, hurtself, parity, soundfind, aottest, charhost, ...) have their own `build_*.cmd`; their checks are listed
in `docs/research/TEST_STATUS_INDEX.md`.

Not covered here (need game files or a local game build, so not in a clean clone): `bh_boot.py`, `bh_proof.py`,
`bh_stage.py`, `check_proxy*.ps1` and tests that read `recomps/` or `work/re/`.

## Branch notes

- `api-textures` adds `wasm_test/texture.c` and `test_bh_game_draw.inc` changes: `build_game.cmd` already has a guarded
  `texture.wasm` build line (marked `[api-textures]`); it is skipped until `texture.c` exists. Keep it in the round-2 merge.
