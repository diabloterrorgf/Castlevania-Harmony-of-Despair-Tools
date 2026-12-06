# Behaviour engine, step 1 (HoD-proxy session, 2026-11-25)

Commit **682dcb1** (local, main): `tools/hodproxy/behaviour/`, compiled in only with `-DHOD_FEATURE_BEHAVIOUR=1`
(dev builds: `tools/hodproxy/tests/harness/build_proxy.cmd`), run only when `HOD_BEHAVIOUR` is set. With it set, the proxy logs
`behaviour: engine api 1 (Lua 5.4.9, wasm3 28ecb9af), N cycles/ms` and
`behaviour: self-check passed (Lua ok, WebAssembly ok)`. Not boot-checked in the game yet (needs the user's OK).

## What is in it

| Part | File | Spec |
| --- | --- | --- |
| Lua 5.4.9 + 63 patches | lua/, vendor/apply_lua.py, lua/PATCHES.md | §7, v0.10, v0.12-v0.16 |
| wasm3 main@28ecb9af + 5 patches, flags | wasm3/, vendor/apply_wasm3.py, vendor/flags.txt | v0.4, v0.6 E, v0.14, v0.15 |
| handle table (kind/index/32-bit gen, 1 s reuse) and Lua light-userdata handles under one locked metatable | bh_handles.h, bh_lua.h | v0.16, v0.17 |
| per-mod recursive lock (depth 4, one mod per worker, 0.25/2 ms caps, 50 ms per owner update, try-only in game sections) | bh_modlock.h, bh_thread.h (TlsAlloc slot) | v0.5, v0.6 A, v0.8-v0.12 |
| lock-free snapshot tables (publish never dropped: pending until it can go out) | bh_snapshot.h | v0.8, v0.9 |
| three-buffer draw lists per (mod, owner), cut back on a stopped handler | bh_drawlist.h | v0.7 B, v0.8, v0.14 |
| CPU time guard (wall deadline, CPU read at it, excluded calls, nested entries) | bh_timeguard.h, bh_clock.h | v0.15-v0.17 |
| memory (16 MB Lua+WASM, uncatchable refusals, 256 KB reserve in engine functions, bytes charged) | bh_memory.h, bh_lua.h | v0.13-v0.16 |
| Lua entries: count hook /1000, stops re-raised past pcall, 3 time stops in 10 s, nested entries, curated libs, require at load | bh_lua.h | §7, v0.10-v0.17 |
| WASM: gas armed before compile, all compiled at load, any trap fatal, memory.grow to the mod's room, no nested entry | bh_wasm.h | §8, v0.13-v0.16 |

Tests (`tools/hodproxy/tests/harness`): core 53, Lua 57, WebAssembly 19: all pass. The dev DLL adds no static TLS and no
exception or console handler imports (checked with llvm-readobj against the release DLL).

## Spec points that don't hold against the code (please amend)

1. **wasm3 version (v0.4 "v0.9.x pinned").** The v0.9.0 tag has **no** gas metering (`m3_SetResourceLimit`,
   `d_m3HasGasMetering`), **no** `M3_THREAD_LOCAL` and **no** `d_m3GuardedMemory`; its own sample app says gas works
   only on pre-instrumented modules. All three are on main after the tag. Pinned: main **28ecb9af6d20...**
   (2026-09-29, tarball sha256 5ecbb885...). Also: gas must be armed **before** the module is compiled (wasm3
   instruments only code compiled after arming); the engine arms, then parses, loads and compiles everything.
2. **Gas units (v0.3 B "2,000,000 gas").** wasm3 counts in units of 1/10,000 gas (`M3_GAS_UNITS_PER_GAS`) with ewasm's
   costs: an ALU op is 45 units, a branch 90, an access 120, a divide 36,000. The engine sets **10^8 units per handler
   (about 2M typical ops)**, ×10 at load. Measured: 1,000 iterations of a small loop = 0.86M units. Please restate the
   budget as "≈2M typical ops (10^8 wasm3 gas units)", to measure.
3. **`luaF_newtbcupval` raising (v0.14) breaks Lua's own buffers.** `luaL_Buffer` marks its storage box to-be-closed
   with `lua_toclose` from C (lauxlib), so `string.rep`, `table.concat`, `gsub` and `format` with a large result all
   failed. The second guard is in the VM instead: **`OP_TBC` raises**, and a **generic `for`'s closing value (its 4th
   value) must be nil or false** (otherwise a script `__close` would run on loop exit; v0.14 said "generic for uses
   it", which is only true for the nil case). `luaF_newtbcupval` is untouched.
4. **"No TLS directory" (v0.4 dumpbin check).** The release DLL already has a TLS directory: libcmt's own 8 bytes of
   TLS data, and it boots. The check is "no TLS data beyond the CRT's" (both DLLs: 8 bytes).
5. **Finalizers from C (v0.15 "Lua marks finalizers only in setmetatable").** It is `lua_setmetatable` (the C API),
   which the base library's `setmetatable` calls. lauxlib's buffer box sets a C `__gc`/`__close` that way; they free
   memory only and run no script code. Rule for the engine: its own C code never sets a metatable with `__gc`.
6. **Physics queries excluded "by wall time" (v0.17).** Implemented as: their wall time pushes the deadline back, and
   their CPU is not subtracted. Say if you meant otherwise.
7. **Numbers to measure** (first figures in the code): allocator charge 1 instruction per 16 bytes grown; library charges
   mostly per 16 bytes or per element; a front `table.insert` into a 2,000-element table costs ~200k (the whole handler
   budget), so the 200k handler budget may be tight for real scripts (Nathan-sized: to measure with step 3).

## Left for later steps (not in step 1)

The script API (`hod.*`), events and hooks, deferred actions and drains, the off-thread queues, claims/rules/modifier
tables built on bh_snapshot.h, the `hod.data` views, the separate WASM validator in front of wasm3 (MVP only: refuse
bulk memory/0xFC ops; wasm3's own validator runs at compile), loading the mods `HOD_BEHAVIOUR` lists (needs your
`behaviour` block and the start-build file layout), the per-frame/per-owner budgets, and the engine-wide caps.

## Review round 1 (2026-11-25, stopped by the user's "find a stopping point")

High reviewer: 3 MAJORs, not fixed yet (details in docs/start_here/HOD_PROXY_START_HERE.md §5): a wasm3 memory
limit of 0 means unlimited; nested same-mod Lua entries are not charged to the outer budget; Lua calls that can raise
outside a protected call in lm_load (a mod near its cap could make Lua abort the game). The max reviewer was stopped
unfinished. The lock-free structures (snapshot, draw list, handle table) were walked and found sound.
