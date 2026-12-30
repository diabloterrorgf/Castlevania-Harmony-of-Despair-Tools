# OpenHoD: a fork of HarmonyRecomp

This repository is a fork of [HarmonyRecomp](https://github.com/Wrexxial/HarmonyRecomp) by
Wrexxial and contributors, built on the ReXGlue SDK. It is used by the HoD Map Editor project to move mod support
from runtime patches into source. The plan is `docs/research/RECOMP_FORK_PLAN.md` in the HoD Map Editor checkout.

- **Published** as source beside the HoD Tools, without the game's code (`README.md`, "The game's code").
- **Licence:** HarmonyRecomp's code stays under its BSD 3-Clause licence (`LICENSE`); what OpenHoD added is under the GPL,
  version 3 or later, like the HoD Tools, with the additional permission in their `NOTICE.md`. All credit for the recompilation goes to the HarmonyRecomp contributors.
- **Third-party code linked in (F7 online, `src/online/`):** Valve's
  [GameNetworkingSockets](https://github.com/ValveSoftware/GameNetworkingSockets) v1.6.1 (BSD 3-Clause, Copyright
  Valve Corporation) and Google's [protobuf](https://github.com/protocolbuffers/protobuf) v21.12 (BSD 3-Clause,
  Copyright Google Inc.). Their licence texts must ship with any build that links them. They are built outside this
  repository by `tools/recompfork/build-gns.cmd` in the HoD Map Editor checkout. Rooms by code also use
  [Monocypher](https://monocypher.org) 4.0.2 (BSD 2-Clause or CC0), in `src/online/room/monocypher/` as it comes, with its licence.
- **No game data here:** game files, extracted assets and generated code stay out of git, as upstream's
  `.gitignore` already ensures.

## Branches
- `upstream`: HarmonyRecomp's release tags only (starts at v0.6.0, 2d977c2). Never commit to it.
- `main`: the fork. Upstream tags are merged in with merge commits, never rebased.

## Building
Run `tools\recompfork\build-hodfork.cmd INSTALL_DIR` from the HoD Map Editor checkout. It uses the same compiler as
upstream, the prebuilt SDK copy in `recomps\hodfork\sdk\`, and the version in `version.txt`. It then
writes `openhod.json` beside the exe.

`version.txt` is OpenHoD's version, there alone: `1.0.0` for a release, `1.0.0-test.24` for a test build (the number is the
train's). The window title, the file properties, the log, online and `openhod.json` take it from there.

The program is `OpenHoD.exe` with `OpenHoD.toml` (`src/names.h`; up to 2026-12 `harmonyrecomp`). The generated code and the
CMake targets keep the project name `harmonyrecomp`.

## Phase F1 (2026-12-12)
The fork's code is v0.6.0 unchanged. Its identity is only the version string (`v0.6.0-hod.0`, shown in the log and
the F6 window title) and `openhod.json`.

The window title and lobby protocol are unchanged on purpose:
- the HoD tools find game windows by their title;
- the lobby marking belongs to phase F7.

## Phase F2 (2026-12-12): the mod host skeleton
`src/hod/` holds the mod host (`host.h`), its event bus (`bus.h`, whose header states the threading rules every hook
follows) and the declared hooks (`hooks.toml`). After editing `hooks.toml`, run `python src/hod/gen_hooks.py`;
`scripts/build.py` refuses to build with stale generated files. Offline tests: `src\hod\tests\run_tests.cmd` and
`src\online\tests\run_tests.cmd`; their parts run side by side (`--jobs N`, `--only REGEX`, see `src\hod\tests\run_parts.py`).

With no subscriber a hook returns at once and changes nothing, and in F2 nothing subscribes, so the game plays as
stock. The host reads the HoD Mod Loader's inputs and logs them (`openhod ...` lines in the game log; `hodfork ...` before the rename). It stays off
when the HoD proxy (`dxgi.dll`) is next to the exe.
