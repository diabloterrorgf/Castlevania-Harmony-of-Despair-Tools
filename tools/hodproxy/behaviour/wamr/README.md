# wamr: the proxy's AOT tier (WASM_LOADTIME_COMPILE.md C2, shipped from 2026-12-01)

WAMR 2.4.6's AOT runtime in the proxy, behind two flags:

- **compile time** `HOD_WASM_AOT=1`: the release `tools\hodproxy\build.cmd` (from 2026-12-01, in-game B5 met) and the dev
  builds (`tools\hodproxy\tests\harness\build_proxy_aot.cmd`, `build_aot.cmd`, `proof-bench\offline\engine_aot.cmd`). All build
  WAMR from `src` (its AOT runtime files, unchanged, vendored by `vendor_wamr.py` from the checked tarball);
- **run time** `HOD_WASM_AOT_DIR=<folder>`: unset, every module runs on wasm3 as before. The Mod Loader's Start sets it
  when it compiled a script (`tools\hodlib\aotcache.py`, with `tools\bin\wamr`'s hodwasmprep + wamrc).

Release packaging: `build_wamrc.cmd` builds `wamrc.exe` (C1's recipe, `wamrc_shims.cmake`, `__FILE__` trimmed so it
passes `leakcheck.py`) into `work\wamr_build_2.4.6`; `tools\build_exe.py` builds `hodwasmprep.exe` and copies both, with
the license notices, into `tools\bin\wamr`; `make_package.py` refuses a package without them. Release proxy checks:
`tools\hodproxy\tests\harness\check_release_proxy.ps1`.

wasm3 stays the default and the fallback. How a module moves to the compiled tier, the imports bridge, gas, memory and
stack: the header of `..\bh_wasm_aot.h`. The gas pass: `..\bh_wasminject.h`.

| File | What |
| --- | --- |
| `build_wamr.cmd` | compiles WAMR's AOT runtime from `src` plus the files below into an object folder |
| `src/`, `vendor_wamr.py` | WAMR 2.4.6's AOT runtime files and headers, unchanged, with its `LICENSE` (Apache-2.0 WITH LLVM-exception) |
| `build_wamrc.cmd`, `wamrc_shims.cmake` | builds `wamrc.exe` from the full WAMR source (`work\wamr_src_2.4.6`, git-ignored) against the repo's LLVM 20 |
| `hod_wamr_platform.c` | the WAMR platform layer instead of WAMR's Windows files: **W2** (no TLS: the stack boundary read per call), **W3** (`MMAP_MAP_32BIT` maps below 2 GB), SRW-lock mutexes, no sockets/files/threads |
| `hod_wamr_platform_posix.c` | the same layer for OpenHoD builds on Linux and Android (pthread, `mmap`; flushes the instruction cache, which WAMR's own POSIX file leaves out and arm64 needs); which WAMR files such a build compiles: `vendor_wamr.py` `sources_for(target)` |
| `hod_wamr_glue.c` | a function instance by index; memory.grow's ceiling (WAMR internals) |
| `hod_m3_glue.c` | a wasm3 function's index (wasm3 internals) |
| `hodwasmprep.cpp` | the proxy's precheck + gas pass as a command: `<module.wasm> <folder>` writes `<folder>\<key>.wasm` |
| `make_aot.py` | compiles every `<key>.wasm` in a folder to `<key>.aot` + `<key>.aot.fnv` with wamrc (`work\wamr_build_2.4.6\wamrc.exe`) |

## Making a module's .aot

Either way gives the same key (FNV-1a 64 of the gas copy):

1. `hodwasmprep.exe main.wasm <folder>` (built by `tools\hodproxy\tests\harness\build_aot.cmd`), then `py -3 make_aot.py <folder>`;
2. or run the dev proxy once with `HOD_WASM_AOT_DIR=<folder>`: a module with no `.aot` yet writes its gas copy there
   (`<key>.wasm`) and runs on wasm3; then `make_aot.py <folder>` and run again.

The proxy logs one line per module: `AOT (dev): compiled tier (key ...)` or `AOT (dev): <why> (key ...); runs on wasm3`.

## Tests (offline, `tools\hodproxy\tests\harness`)

- `sh run_aot_all.sh`: every WASM suite on wasm3, then on the AOT build without and with the flag (a dump pass,
  `make_aot.py`, the compiled pass); each suite's checks must pass on both tiers.
- `test_bh_aottest.cpp` (`wasm_test\aotmod.c`): a golden checksum, and gas, host-call gas, OOB, divide by zero,
  shadow-stack and native-stack overflow, a host-call trap, each failing the mod closed; a tampered `.aot` falls back.
- `check_proxy_aot.ps1`: TLS 8 bytes, the same exports, the one new import (`GetSystemInfo`), no static constructors.
- `proof-bench\offline\engine_aot.cmd --runs 3`: the B5 workloads through the real engine path on the compiled tier.
