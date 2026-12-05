# wasm3 for the HoD behaviour engine

wasm3 (MIT licence, LICENSE here) at commit 28ecb9af6d2040e474a70f7cb7f43666740141fb (main, 2026-09-29),
from https://github.com/wasm3/wasm3/archive/28ecb9af6d2040e474a70f7cb7f43666740141fb.tar.gz
(sha256 5ecbb8851bd9acb54a83be10f0536167cb0da13b007406578761672b0bd94b18). The built-in gas metering, the
`M3_THREAD_LOCAL` switch and `d_m3GuardedMemory` exist on main only (the v0.9.0 tag has none of them).
Made by work/behaviour_dev/wasm3_patch/apply.py; left out: the WASI, libc, tracer and uvwasi bindings.

Build flags (every compile of these sources): `-Dd_m3GuardedMemory=0 -DM3_THREAD_LOCAL= -DM3_HAS_THREAD_LOCAL=0 -Dd_m3HasRefTypes=0 -Dd_m3HasExtendedConst=0 -Dd_m3HasMultiMemory=0 -Dd_m3HasMemory64=0 -Dd_m3HasCompactImports=0 -Dd_m3HasWideArithmetic=0 -Dd_m3HasAtomics=0 -Dd_m3HasExceptionHandling=0 -Dd_m3HasTypedRefs=0 -Dd_m3HasStackSwitching=0 -Dd_m3HasSnapshots=0 -Dd_m3HasGasMetering=1 -Dd_m3VerboseErrorMessages=0 -Dd_m3RecordBacktraces=1 -Dd_m3EntryKeepsFrame=0 -Dd_m3MaxFunctionStackHeight=2048` (the last: the compile's stack scans cost up to this height per
step; 2048 slots is locals + operands per function, far above compiled C)

| File | Patch |
| --- | --- |
| m3_env.h | a counter of gas checks for the time guard (v0.15: every 64th gas check) |
| wasm3.h | a trap for the time guard |
| wasm3.h | the engine's time-guard callback (nonzero: trap) |
| m3_exec.h | the gas op checks the time guard every 64 checks (v0.14/v0.15) |
| m3_env.c | (the callback's definition) |
| wasm3.h | host functions pay for their own work from the gas budget (v0.21 C) |
| m3_env.c | (the gas spend's definition) |
| m3_compile.c | a divide or remainder costs 900 units, 20 adds (upstream's ewasm table: 36,000, 800 adds, ~2,500 per handler) |
| wasm3.h | a backtrace frame's function from its module offset (tracebacks, follow-up B) |
| m3_env.c | (its definition) |
| m3_env.c | a freed runtime frees its last trap's backtrace frames (tracebacks, follow-up B) |
