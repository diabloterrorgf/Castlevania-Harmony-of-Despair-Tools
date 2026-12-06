# WASM compiled at load time on the player's PC, and "pure function" hooks (2026-11-30, Opus; design only)

User question: may the proxy compile a mod's WebAssembly to native code on the player's PC (JIT or AOT), so heavy
mods run near native speed? The rule "no compiled mod code ships" still holds: a `.hodmod` carries only `.wasm` (or
Lua). Any native code is made on the player's machine from that `.wasm`, kept in a local cache, and never shipped or
shared. Also wanted: a **pure function** hook kind. The engine may call it on hot paths or other threads: numbers in,
numbers out, no `hod.*` calls, no shared state.

**Status:** research and design. Nothing is built. Spec text in §6 takes the next free version number when merged.
It is called **v0.WC** here. v0.26 is taken (attack speed); item events will probably be v0.27; the
COMPILED_MODS_TO_LUA_PLAN's kinds are "v0.LK".
**Owner of any build:** the proxy writer (`tools/hodproxy`). This doc changes no code.

**Short answer:** yes, as an **optional second tier**. The tier is WAMR's AOT runtime inside `dxgi.dll`. The Mod
Loader runs `wamrc` on the player's PC to fill a local cache. wasm3 stays the default and the fallback. Metering
moves into a **gas-injection pass** that the proxy and the Mod Loader share, so both tiers count the same gas and
stop a mod at the same point. Pure functions are a WASM-only kind. They also run on wasm3 (slower), and where their
input range is small the engine **bakes them into tables at start**. That keeps COMPILED_MODS_TO_LUA_PLAN's
"tables first" rule for the hottest paths.

Sources are listed at the end. **(verified)** means I read it in the source or docs on 2026-11-30. **(guess)** is my
estimate. **(unverified)** means I looked and couldn't settle it.

---

## 1. Where we are today (facts from this checkout)

- **wasm3**, pinned to main `28ecb9af` (`tools/hodproxy/behaviour/wasm3/PATCHES.md`). It is compiled as C by
  `tools/hodproxy/tests/harness/build_proxy.cmd` with the portable clang 20.1.8 (`toolchain/clang+llvm-20.1.8-x86_64-pc-windows-msvc`).
  It is linked statically into `dxgi.dll` with `-static`, `libcmt` and `/OPT:REF`. Flags are in `behaviour/vendor/flags.txt`:
  no guarded memory (software bounds checks, no `__try`), no thread-locals, gas metering on, and every post-MVP
  proposal off.
- **Gas** counts in 1/10,000 units. The budget is 1e8 units per handler (about 2M ops), 4e8 per owner per frame, and
  8e8 for host characters (v0.21 H, CH-4). Three local wasm3 patches add: the time guard every 64th gas check, a trap
  for it, and host functions charging their own work to the gas (v0.21 C).
- `bh_wasm.h` gives one runtime per module, arms gas before the compile, and compiles every function at load
  (`m3_CompileModule`, so nothing compiles lazily in a hot path). It sets a memory limit that is never 0, and maps
  traps to "gas budget spent" or "time guard". A separate validator `wasm_precheck` (`bh_wasmcheck.h`) runs first.
  It was fuzzed with 180,000 mutants (spec, H5 notes).
- **Sizes:** release `tools/bin/hodproxy/dxgi.dll` (no behaviour engine) is 963,584 bytes. The dev proxy with Lua 5.4
  and wasm3 (`tools/hodproxy/tests/harness/out/speed_atk_proxy/dxgi.dll`) is 1,790,976 bytes.
- `check_proxy.ps1` checks each build: TLS directory exactly 8 bytes (from the C runtime), only listed imports added,
  no `SetConsoleCtrlHandler` and no `AddVectored*`. Every proxy build gets a boot check in game. Memory rule: no
  `thread_local` in our code (thread_local plus a 66 KB DllMain crashed the game at boot).
- **Threads (spec v0.5):** hooked functions run on 4+ host workers. Each mod has one lock. Return-value events block
  their worker under the mod's lock. Stat getters and collision never call scripts: they read declarative,
  lock-free data (modifiers, and the plan's `cell_shapes`).
- `toolchain/.../lib` holds LLVM 20's static libraries (`LLVMCore.lib`, `LLVMX86CodeGen.lib`, `LLVMOrcJIT.lib`, ...),
  so a `wamrc` can be built locally without downloading LLVM. One catch: WAMR pins LLVM **18.1.8**
  (`build-scripts/build_llvm.py`), and whether it builds against 20 is **unverified**.

---

## 2. Candidates

### 2.1 Comparison

| | **wasm3** (today) | **WAMR AOT** (`wamrc` at Mod Loader time + AOT runtime in the proxy) | **WAMR fast JIT** | **WAMR LLVM JIT** | **WAMR fast interpreter** |
| --- | --- | --- | --- | --- | --- |
| Added DLL size | Already in (~0.8 MB of the dev proxy's growth is Lua + wasm3 + engine together; wasm3 alone not split out) | AOT runtime: "~29.4K" text on Cortex-M4F (README, verified as a vendor claim); on x86-64 Windows with the loader, relocations and `invokeNative` **guess 80-150 KB**. `wamrc.exe` is a **separate tool** linking LLVM's X86 back end: **guess 30-60 MB** (not measured; release asset sizes didn't load) | asmjit + C++ codegen, fetched by CMake (`iwasm_fast_jit.cmake`, verified); size not quoted (**guess 300-600 KB**) | All of LLVM inside `dxgi.dll` (tens of MB): **out** | "~58.9K" text on M4F (vendor) |
| x86-64 Windows | Yes (in use) | wamrc: documented Windows build, `--target-abi=msvc`, and size-level 1 forced for msvc because Windows "can not memory map out 0-2GB memory" (`wamrc/main.c`, verified). Runtime: Windows platform layer, `invokeNative_em64.asm` (verified file names) | x86-64 only (cmake FATAL_ERROR for other targets, verified). Windows **not stated or tested** | Unverified | Yes |
| thread_local / TLS | Removed by flags (in use) | `win_thread.c`: `static os_thread_local_attribute uint8 *thread_stack_boundary` is **unconditional** `__declspec(thread)` (verified). `exec_env_tls` and `thread_signal_inited` are only under `OS_ENABLE_HW_BOUND_CHECK` (verified). The thread-data pointer uses `TlsAlloc` (an API call, not a TLS section). **Needs one local patch** (§4 W2) | Same as AOT, plus C++ statics in asmjit (**unverified**) | n/a | Same as AOT |
| Static constructors | None (C) | None expected (C). To check with a `.CRT$XC*` scan (§4) | asmjit is C++: likely (**unverified**). Boot risk | n/a | None expected |
| Fault handlers | Off (`d_m3GuardedMemory=0`) | `AddVectoredExceptionHandler` only under `OS_ENABLE_HW_BOUND_CHECK`, which is off when `WAMR_DISABLE_HW_BOUND_CHECK=1` (verified) | same | same | same |
| Interruption / budgets | Built-in weighted gas + our time-guard patch | **No built-in metering for AOT.** `WAMR_BUILD_INSTRUCTION_METERING` is "only supported by the interpreter (classic and fast)" (`build_wamr.md`, verified). AOT's suspend-flag checks at loop back-edges only run for shared memory (`check_suspend_flags`, verified), so they don't apply to us. `wasm_runtime_terminate` from another thread: **unverified** for AOT. So metering must be **injected into the module before `wamrc`** (§3.2). Then gas, time guard and call depth are ordinary wasm code that the AOT compiles natively | No metering (same doc). Injection would work too | n/a | Built-in instruction count (unweighted) |
| Memory sandbox | Software bounds checks | `wamrc --bounds-checks=1` emits software checks. It is required when HW bound checks are off (product-mini README, MinGW section, verified). The default on 64-bit is guard pages + VEH, which we refuse | HW checks by default (**unverified** whether a software mode exists) | | Software |
| Code memory | wasm3 "compiles" to its own threaded code (data, not executable) | The AOT loader maps code with `os_mmap`. On Windows, EXEC+WRITE gives `PAGE_EXECUTE_READWRITE` (`win_memmap.c`, verified). `os_mprotect` exists, so a patch can make code read+execute after relocation (§4 W2) | RWX pages for JIT output | | none |
| Host-call ABI cost | `m3_LinkRawFunction`: args through wasm3's value stack, plus our handle and lock work | Natives with signatures known at compile time (`wamrc --native-lib`) are called through a function-pointer table. Unknown ones go through `aot_invoke_native`, which is slow (`perf_tune.md` 8.1, verified). Host→wasm "quick AOT entry" covers 0-4 i32/i64 args (`perf_tune.md` 8.3). Our `hod` imports use f64 and i32, so most host→wasm entries would take the general path (**guess:** under 100 ns, small next to the engine's own handle and lock work) | similar | | interpreter call |
| Exceptions out of host calls | Trap codes (in use) | After a native call, AOT code checks `cur_exception` on Windows targets. Seen in `aot_emit_function.c` (`check_exception_thrown`; partly from a summary of the file, **to verify**). Our injected gas check never relies on it: it ends with `unreachable` (§3.2) | | | |
| Licence | MIT | Apache-2.0 WITH LLVM-exception (verified). Needs the NOTICE/licence text in the release's third-party notices. The wamrc binary also carries LLVM's licence (same) | same | same | same |
| Build with our toolchain | In use | CMake, documented for MSVC and MinGW. clang targeting `x86_64-pc-windows-msvc` is **not documented** (guess: works; WAMR's x64 `.asm` needs `ml64` or an `.s` variant; `invokeNative_em64.s` exists). Plan: compile the few AOT-only C files directly in `build_proxy.cmd`, like wasm3, with no CMake in the proxy build. `wamrc` is built once with CMake against `toolchain/.../lib` (LLVM 20 vs pinned 18: unverified) | asmjit fetched at configure (a download in the build: refused) | | |
| Maintenance / security | Single author. A 2026 burst of work, but the README still says "minimal maintenance". Bad CVE history. Pinned and fuzzed | Bytecode Alliance, regular releases (2.4.6 on 2026-11-17, verified). Many CVEs, fixed promptly; most are in WASI, libc-builtin, fast-interp and JIT, which we don't build. The AOT **loader** parses a file we made ourselves (§3.4), which lowers its exposure | | | |

### 2.2 Others considered (small C/C++ only)

- **wasm2c (WABT, Apache-2.0) and w2c2 (C89, MIT):** translate wasm to C, which a C compiler then builds. w2c2's README
  claims "~7% slower than native" on CoreMark. On a player's PC both need a C compiler at Mod Loader time: clang,
  the 4.0 GB toolchain here, or an embedded TinyCC with poor code. **Out** for players. Possibly useful later as a
  dev-only check (§5 B4).
- **WAVM** (C++, BSD, LLVM JIT): LLVM inside the DLL, and "doesn't seem to be maintained" (00f.net 2023). **Out.**
- **Wasmtime/Cranelift, Wasmer, WasmEdge:** Rust or large C++. Minimal executables are 22 MB, 16 MB and a 45 MB
  library (00f.net 2023). They bring Rust std or C++ runtimes into an injected DLL. **Out.**
- **WAMR classic or fast interpreter instead of wasm3:** fast-interp is ~2x classic (vendor). In 2021 libsodium it was
  "slower than wasm3 on every single test" (00f.net 2021). No reason to switch interpreters.

**Verdict:** WAMR AOT is the only candidate that fits: small runtime in the DLL, the compiler outside it, plain C,
and no fault handler or TLS left after one patch. Fast JIT is the runner-up but fails on C++ statics, a configure-time
download, Windows being untested, and HW bounds. LLVM JIT is out on size.

---

## 3. How the compiled tier would work

### 3.1 Flow

1. **Install** (unchanged): a `.hodmod` carries `.wasm` only. The installer **refuses** any `.aot`, `.o`, `.dll` or
   `.exe` entry (new check; this is the "never shipped" rule made concrete).
2. **Mod Loader Start**, for each enabled WASM module whose manifest doesn't say `"compile": "never"`:
   0. **No work when nothing changed (user, 2026-11-30):** the Mod Loader keeps `aotcache\index.json`, mapping
      the sha256 of the mod's original `.wasm` plus the injector, `wamrc` and AOT runtime versions to the line it
      wrote last time (key, output hash, depth cap). If that entry exists and its `.aot` file is still there, the
      line is reused and steps 1-4 are skipped: no prep, no compile, no stack-usage read. Only a changed or new
      module, a new tool version, or a missing or pruned `.aot` runs them. The proxy's own check (§3 below) still
      runs every start, so a stale index can never load wrong code; it only falls back to wasm3.
   1. `hodwasmprep` (a small CLI built from the **same C source** as the proxy's validator and injector, §3.2)
      validates the module, injects metering, and writes `prepped.wasm`.
   2. The cache key is the sha256 of: the prepped bytes, the injector version, the `wamrc` version, the proxy's AOT
      runtime version (`AOT_CURRENT_VERSION`), and the CPU feature flags passed.
   3. If `%LOCALAPPDATA%\HoDMapEditor\aotcache\<key>.aot` is missing, run
      `wamrc --target=x86_64 --target-abi=msvc --cpu=x86-64-v2 --bounds-checks=1 --stack-bounds-checks=0 --disable-simd --opt-level=3 --size-level=1 --native-lib=<hod imports> -o <key>.aot prepped.wasm`.
      `x86-64-v2` is a conservative fixed CPU so the cache stays valid when the user changes hardware; WAMR's
      `check_machine_info` refuses a wrong target anyway (verified). SIMD stays off because the validator is MVP-only.
      The time limit is 30 s per module. A failure means that module runs on wasm3, with one log line.
   4. Read the module's worst native frame size from `wamrc --stack-usage=<file>` (option name **to verify** in C1;
      if `wamrc` has no such output, the module gets no AOT and runs on wasm3) and compute its depth cap (§3.2).
   5. Write `aotcache.txt` for the start: `<mod> <script> <key> <sha256 of the finished .aot> <depth cap>` lines,
      in the start's environment like `stores.txt`. It is rewritten at every Start by the Mod Loader.
3. **Proxy load** (`bh_wasm` load path):
   1. Run the **same** validator and injector on the mod's `.wasm`, so the proxy never trusts the cache's input.
   2. Compute the key from the proxy's own prepped bytes. If `aotcache.txt` names that key, **hash the `.aot` file's
      bytes** (a small sha256 in proxy code, so no new import; or `BCryptHash`, then listed in `check_proxy.ps1`)
      and compare them with the line's output hash. Only on a match load it, read into proxy memory once, so the hash
      covers exactly the bytes loaded. Otherwise run the **same prepped bytes** on wasm3.
   3. A key or output-hash mismatch, a load error or a missing file → wasm3, with one log line. Never a refusal of
      the mod.
4. **The cache is local only.** It is never written into packages or uploads. `publish_snapshot.py` must exclude
   it; it sits outside the repo anyway. The Mod Loader prunes entries unused for 30 days.

### 3.2 One metering for both tiers: the injection pass

wasm3's built-in gas and an injected counter would count differently. The spec's rule is "budgets are instructions,
not wall-clock, so every machine turns a mod off at the same point" (§2). So the injected counter becomes **the** gas
for every WASM module once the compiled tier ships, on wasm3 too. wasm3's own gas is then compiled out
(`d_m3HasGasMetering=0`), and with it two of the three gas patches. The time-guard patch moves into the injected
check. This keeps one count, whichever tier a machine uses.

The pass (C, in `behaviour/bh_wasminject.h`; Python reference copy in `tools/hodlib/` for tests):
- Adds a mutable global `$gas` (i64, in the existing 1/10,000 units). At each **basic-block head** (function entry,
  loop head, after each `if`/`else`/`br_if` target, after each call) it adds a block cost `$gas -= cost` using the
  **same per-op weight table** as today's wasm3 build. That keeps budgets and the "~45 units per ALU op" figure;
  counts differ from today's wasm3 by block boundaries only.
- When `$gas < 0` it calls the import `hod.__gas(i32 site) -> i32`. The host checks the frame and owner budgets and
  the **time guard** (as the wasm3 patch does every 64 checks: the host hands out gas in slices of 1/64 of the
  budget, so the time check runs about 64 times per budget). It refills `$gas` with the next slice through the
  instance's global (WAMR `wasm_runtime_get_global`/set, or wasm3 `m3_SetGlobal`; both API names to check), or
  returns 1 = stop. The injected code then runs `unreachable`. A stop is a trap in both runtimes, whether or not
  AOT checks exceptions after host calls.
- **Call depth:** global `$depth` (i32), +1 at function entry and −1 before each return or tail. Past the
  module's **depth cap** → `unreachable`. This replaces wasm3's stack scans and WAMR's native stack check, which is
  off with HW bounds off. At entry the engine still checks for 256 KB native headroom (spec v0.16).
  The cap is **structural, never a guess**. On wasm3 it stays 512. On AOT each frame is a native frame (-O3 inlining
  can make one several KB), so the cap is `min(512, 128 KB ÷ worst frame size)`, taken from `wamrc`'s stack-usage
  output (§3.1). The 128 KB is half the headroom, leaving room for host calls made from the deepest frame. A
  module whose cap would fall below 64 gets no AOT (wasm3 fallback, logged). The cap is passed to the injected
  code as an instance global set at load; it is not baked into the prepped bytes, so the cache key and gas stay
  the same on both tiers. B2 checks the result; it is not the protection. **Determinism note:** a deep recursion
  that is fine on wasm3 (cap 512) could trap on AOT (lower cap). Budgets stop at the same gas, but a depth trap
  could differ between tiers, so mod makers are told to keep recursion under 64 (the floor both tiers honour). The
  debug overlay warns past 64.
- **Host-call charging (v0.21 C):** host functions keep charging their own work. They call
  `bh_wasm_spend(units)`, which subtracts from the `$gas` global through the runtime API.
- **Refused shapes:** the validator already refuses everything post-MVP. The pass also refuses a module that defines
  or imports a global named like ours, or exports `$gas`/`$depth`. They are internal and never exported.
- **Cost:** injected counters usually add **10-30%** on interpreters and about the same on compiled code with
  frequent short blocks (**guess**; no measurement for our weights). In exchange, both tiers count the same gas.

### 3.3 Memory, stack and traps on the compiled tier

- `--bounds-checks=1`: every load and store is checked in software. HW bounds stay off (no VEH, no 8 GB
  reservation). The memory limit is set exactly as today (never 0; 1 byte when no room is left), through WAMR's
  instantiation heap/memory arguments. **To check:** how WAMR caps `memory.grow` (`max_memory_pages` in the
  instantiation args, or the module's own max; the validator can rewrite the max).
- The code pages are made read+execute after relocation (`os_mprotect`, W2 patch). No RWX page stays mapped while
  mods run.
- A trap (OOB, `unreachable`, divide by zero) becomes `wasm_runtime_get_exception` → the same fail-closed path as
  wasm3's trap codes.
- **A trap inside AOT code** unwinds by returning through each frame, not with SEH or `longjmp`. With HW bounds off,
  every AOT function checks the exception flag at its return block (`EXCE_ALREADY_THROWN`, verified in
  `create_func_return_block`). No native unwinding crosses game frames, which keeps the spec v0.6 rule.

### 3.4 Trust model

- The `.aot` is made on the player's PC by the player's own Mod Loader, from bytes the proxy re-derives and
  re-hashes. The output hash in `aotcache.txt` catches a corrupt, stale or swapped cache file. It does **not** stop
  a local attacker who can rewrite both the cache and `aotcache.txt`, but such an attacker can already replace
  `dxgi.dll` or the Mod Loader. So the cache is no weaker than the files already on the PC. Mods from the internet
  can't place native code: the installer refuses it, and the cache folder is outside every package path.
- Online play needs no mod match (user 2026-11-23). One player compiling and another not changes speed only, since
  gas is the same (§3.2). A mod stops on the same gas on both machines.
- Determinism caveat: AOT and wasm3 agree on wasm semantics. The known non-determinism is NaN bit patterns, which
  both runtimes pass through from the CPU. Mods mustn't send NaN payloads over `hod.net` (already refused: "floats
  only as normal finite values", v0.6 F).

### 3.5 Threads on the compiled tier

The engine's rules don't change: one instance per mod, used only under the mod's lock (v0.5). WAMR needs an
`exec_env` per instance (`wasm_runtime_create_exec_env`), used by whichever worker holds the lock. That is the same
shape as today's wasm3 runtime, with no thread affinity, **once W2 removes `thread_stack_boundary`** (it caches one
worker's stack bounds in TLS). Pure functions (§4) are the one place where instances run without the mod lock: a
fixed pool of 16 instances per pure module, each claimed by one caller at a time.

---

## 4. The "pure function" hook kind

### 4.1 What it is for

COMPILED_MODS_TO_LUA_PLAN §2 says a script can't run on paths that are (a) very hot, (b) inside a game lock, or (c)
return-value paths that must answer at once. Those paths get declarative kinds (tables). A pure function sits
**between a table and a script**. It suits a rule too rich for a table that still only maps numbers to numbers. The
order of preference stays:

1. **A table / kind** (COMPILED_MODS_TO_LUA_PLAN, modifiers): always first.
2. **A pure function baked into a table at start:** when the input domain is small and finite, the engine calls the
   function at load for every input and stores the results. At run time it is a table read: no VM, no lock, the
   same on either tier.
3. **A pure function called live:** domain too large to bake, but numbers in and numbers out.
4. **A normal handler** (queued, or blocking under the mod's lock): anything that needs `hod.*`.

### 4.2 Declaration (in the `.hodmod` manifest's `behaviour` block)

```json
"pure": [
  { "id": "dmg_curve", "script": "rules.wasm", "export": "pure_dmg_curve",
    "kind": "damage_formula", "bake": false, "default": "native" },
  { "id": "slope_shape", "script": "shapes.wasm", "export": "pure_slope",
    "kind": "cell_height", "bake": true }
]
```

- `kind` comes from a **fixed engine list** (§4.4). Each kind fixes the signature, the call site, the value ranges and
  the default answer. A mod can't invent a call site.
- `bake`: allowed only for kinds whose domain the engine knows to be finite. For those it is required ("bake": true
  is the only accepted value), so the engine never calls them live.
- `default`: what a failed or missing call answers. `"native"` (the game's own value, the usual case) or a constant
  in range.

### 4.3 Rules (checked at load; the validator gets a "pure" profile)

- **Signature:** only i32/i64/f32/f64 params (≤8) and results (≤2), exactly as the kind lists. Anything else is
  refused at load.
- **No imports reachable.** The export's call graph (static: direct calls, plus `call_indirect` through the table
  conservatively counts every function in the table) may not reach any `hod` import. That includes `hod.log`; debug
  builds get a `hod.__pure_log` that is a no-op in release. The gas import is the engine's own, so it's allowed.
- **No shared state, enforced in release too.** No call can see what an earlier call wrote:
  - `global.set` on any mutable global except the toolchain's `__stack_pointer` and our `$gas`/`$depth` is refused
    in the reachable graph. `memory.grow` is refused.
  - The pure profile fixes the memory layout: memory min = max, the data segments end at `__data_end`, and a shadow
    stack of **≤4 KB** sits above it (authors link with `-z stack-size=4096`; the pass reads both from the module's
    `__stack_pointer` initial value and `__data_end`/`__heap_base`, and refuses a module without them).
  - The injection pass's pure mode adds a check before every store: address < stack low → `unreachable`. That makes
    data segments **read-only**. Loads anywhere stay allowed (lookup tables).
  - At each entry the engine resets `__stack_pointer`, `$gas` and `$depth`. After each **live** call it zeroes the
    4 KB stack region (a `memset` of 4 KB, **guess ~100 ns**). So even an uninitialized read sees zeros every time.
    Baked kinds also reset between inputs.
  - So a pure function's result depends only on its arguments, on every machine, whichever instance served it. The
    debug **pure check** (every 64th call re-run on a fresh instance; a mismatch turns it off) stays as a test of the
    engine, not as the enforcement.
- **Instances:** pure functions don't run in the mod's main instance. The engine makes a **fixed pool of 16 pure
  instances** per pure module at load, all at once. Too little memory for all 16 is a load error: the mod fails
  closed at start, never a silent `default` later. A call claims a free instance by an atomic flag (CAS over the 16)
  and releases it after. **No TLS, no thread-id keying.** If all 16 are busy (more concurrent calls than instances),
  the caller retries with `SwitchToThread` (already an allowed import) until one frees up. Every call still gets
  the same answer, only later, so no machine answers differently because it has more threads. An instance is never
  used by two threads at once. Instances share nothing with the mod's handlers. A pure function that wants the mod's
  settings gets them as **parameters** baked by the kind (e.g. a settings slot index) or from data segments.
- **Where live calls may run: lock-free sites only.** Spec §2 and COMPILED_MODS_TO_LUA_PLAN §2(b) forbid scripts
  inside game locks. A **live** pure call keeps that rule: it runs only at call sites outside every game lock. Each
  kind names its site in §4.4, and the spec text lists them. Inside game locks (collision lists, cell probes) only
  **baked** kinds exist, so no VM runs there at all, only a table read. A kind whose domain can't be baked has no
  call site inside a game lock. This keeps plan §2(b) as written; nothing is relaxed.
- **Budget:** a fixed gas cap per call of **1e6 units (~20,000 ops)**, with no time guard (gas bounds it). There is
  no per-frame budget, since the call count is the game's, not the mod's. The engine keeps a per-frame
  **informational** counter for the debug overlay (spec v0.19 budget warnings: past 75% of the cap is logged once).
  Baked kinds run at load under the load budget (×10, 200 ms CPU guard, spec v0.15).
- **Failure:** a trap, a spent cap, or a result out of range or NaN → that call answers `default`. The pure function
  is turned off for the start (every later call answers `default`), one log line is written, and the **whole mod
  fails closed** at its next queued point (spec §2 "failing closed"). That doesn't happen on the hot path itself:
  the hot path only reads an atomic "off" byte.
- **Lua:** no pure kind for Lua. One Lua state per worker, GC on hot paths, and a 200,000-instruction budget per
  call don't fit. Lua mods use tables and modifiers. A Lua mod may ship a small `.wasm` for its pure functions (a
  mod may carry both, spec §1).

### 4.4 What the engine guarantees, and the first kinds

**Guarantees for every pure kind:** a live call may happen on any worker, concurrently with other calls, zero or more
times per game event, and only at the kind's lock-free site. A baked kind is only ever called at load. Results may be cached by arguments. The function is never called during
or after a mod-off, and never re-entered on the same instance. Arguments come only from the game state the kind
names, already range-checked. Results are clamped to the kind's range before use.

Proposed first kinds (each is a separate engine feature for the proxy writer; none is required for the compiled tier
itself):

| Kind | Signature | Call site | Inside a game lock? | Bake? | Notes |
| --- | --- | --- | --- | --- | --- |
| `cell_height` | `(i32 code, i32 x_in_cell) → i32 y` | Collision probes: the plan's `cell_shapes` kind, extended to custom shapes | Yes | **Bake only** (15 codes × 16 px, baked into `g_shape`-style tables at boot) | Keeps the hottest path a table read (plan §2.1, §5). Collision **never** calls a VM |
| `stat_curve` | `(i32 stat, i32 level, f64 base) → f64` | Stat getters on any thread (spec §5.4) | No lock, but hot (any thread) | **Bake only** (level ≤ 99 × stats ≤ 16 = 1,584 entries per player character; larger domains refused at load) | Extends modifiers with a curve. `base` is applied after baking as `scale` |
| `damage_formula` | `(f64 power, f64 atk, f64 def, i32 element, i32 flags) → f64` | Incoming damage, before the `hurt` chain (spec v0.6 "damage rules") | **No**: `hurt` already takes a mod lock there, and the v0.5 lock order says a mod lock is never taken while a game lock is held. So the site is outside every game lock by the spec's own rule. P4 asserts it with the hub's lock-held check | No (f64 domain): **live** | Today this needs a blocking `hurt` handler under the mod lock. A pure function answers without the lock |
| `hit_filter` | `(i32 attacker_kind, i32 target_kind, i32 flags) → i32 allow` | Collision lists | Yes (the collision lock) | **Bake only** (≤256 × 256 kinds × ≤8 flag bits → a 512 KB bitset at most; a larger domain is refused at load) | Lets a mod say "my shots pass through allies of type X" without a queued event |
| `shot_path` | `(f64 t, f64 p0, f64 p1, f64 p2) → (f64 dx, f64 dy)` | Mod shots (M5 shot modules), at the shot's per-frame update, which already runs mod code outside game locks | No | No: **live** | Compiled tier recommended. On wasm3 it costs about 1-3 µs per shot per frame (**guess**) |

### 4.5 Fallback when the compile fails

- The compiled tier is a speed-up only. Every pure function runs on **wasm3 pure instances** with the same prepped
  module and the same gas, so behaviour is identical, only slower.
- A kind may declare `"needs_compiled_tier": false|true`. `true` is reserved for kinds whose live call site can't
  afford an interpreter. None of the first five needs it: `cell_height` and `hit_filter` are baked. If a future kind
  sets it, wasm3 answers `default` and logs "not compiled; using the game's value".
- **Baking makes most of this moot:** baked results are the same whichever tier computed them.

---

## 5. Expected speed (cite or guess)

Our workloads are mostly host-call bound (`strike`, `spawn_shot`, handles, JSON options). There the engine's own
handle and lock work dominates and compiling barely helps. The gains are in **compute**: pure functions, shot paths,
AI search in mod enemies, and the icon-sheet merge (v0.11 G).

| Comparison | Figure | Source |
| --- | --- | --- |
| wasm3 vs native C | CoreMark: native GCC 11.8× wasm3 (2019, i5-8250U). fib(40): ~17× (Linux) / ~23× (Win 10) native | wasm3 `docs/Performance.md` (verified; old numbers, the doc says so) |
| wasm3 vs native, crypto | "Native code is about 30 times faster than wasm3" (x86); ~3% of native on aarch64 | 00f.net 2021 libsodium benchmark (verified) |
| WAMR AOT vs native | 0.68 / 0.94 / 0.79 of GCC -O3 on matrix / gimli / CoreMark | WAMR wiki "Performance", 2020 run (verified; stale) |
| WAMR AOT vs wasm3 | 22.0× / 9.9× / 8.8× faster (matrix / gimli / CoreMark), x86-64 | same wiki (verified; stale) |
| Best AOT runtime vs native | ~2.32× slower (median) on libsodium; iwasm AOT "consistently the fastest runtime" | 00f.net 2023 (verified) |
| Fast JIT vs AOT | "~50% performance of AOT" | WAMR `product-mini/README.md` (verified, vendor) |
| Lua vs native | Lua **5.1** fib(40) ~72× native (wasm3's table); Benchmarks Game fannkuch "Lua" ratio 283 (version not stated) | wasm3 `Performance.md`; benchmarksgame (verified; **no Lua 5.4 figure found**) |
| Lua 5.4 vs wasm3 | **Guess:** 2-5× slower than wasm3 on numeric code (5.4 is somewhat faster than 5.1; wasm3 is a register-threaded interpreter running typed code) | guess, to measure in B5 |
| Our compiled tier vs wasm3 | **Guess:** 5-15× on compute-heavy handlers after injected gas and software bounds checks (each costs 10-30%, guess); ~1× on host-call-bound handlers | guess, to measure in B5 |
| Our compiled tier vs Lua 5.4 | **Guess:** 15-60× on compute | guess |

Every number above is from other machines and older versions. None is a current-version measurement on Windows
x86-64. The benchmark mod (§6 B5) is the real answer.

---

## 6. Recommendation and staged build plan (for the proxy writer)

**Recommendation:**
- Do the **pure function kind and baking first**, on wasm3. Most of the value (collision shapes, stat curves, hit
  filters) is baked, and baking needs no compiler. `damage_formula` live on wasm3 already removes a lock from a
  return-value path.
- Build the **compiled tier second**, behind the benchmark. Ship it only if B5 shows ≥5× on a realistic compute mod
  and boot checks pass. Until then wasm3 is the only tier.
- **One user decision before C3:** the release would ship `wamrc.exe` (LLVM's X86 back end, **guess 30-60 MB**,
  measured in C1) with the Mod Loader. Options: (a) ship it (release grows by that size); (b) dev-only (the tier works
  only for mod makers with the toolchain); (c) skip the tier. My recommendation: (a) if B5 passes. The release is
  1.2 MB of tools today, plus the game-side packages.
- **User decision (2026-12-01):** ship `wamrc.exe` with the Mod Loader if B5 shows **>= 2x** vs wasm3 (not 5x) and
  boot checks pass; below 2x the tier is not shipped.

### Stage P: pure functions on wasm3 (no new runtime)

- **P1** Validator "pure" profile in `bh_wasmcheck.h`: reachable-graph scan, no imports, global and grow refusals,
  signature against the kind. Offline: unit tests, plus fuzz extending `fuzz_precheck.cpp` (the pure profile never
  accepts a module that reaches an import). The pure store check and the gas/depth counters come from the
  injection pass, so **G1 (below) is built before P2**; G2 (switching normal handlers to injected gas) can wait.
- **P2** The pure pool: 16 wasm3 instances per pure module, all made at load (a shortfall fails the mod closed at
  start), claimed by CAS and released after the call, with a `SwitchToThread` retry when all are busy. No TLS, no
  thread-id keying. Per-call reset of `__stack_pointer`/`$gas`/`$depth` and the 4 KB stack zeroing. Offline: a
  thread stress test (32 threads × 1e6 calls against 16 instances; every result equals a single-threaded reference);
  a module with a C `static` counter is refused at load (its store hits the read-only data check), with a test.
- **P3** Baking (`cell_height` → the plan's `g_shape` tables; `stat_curve` → per-character tables; `hit_filter` →
  its bitset) at load, under the
  load budget. Offline: golden tables, and a baked `cell_height` reproducing the six legacy shapes **bit-identical**
  to `collshapes.h` (the plan's golden test).
- **P4** Live kinds `damage_formula` and `shot_path` (the call sites are the proxy writer's: the `hurt` pre-chain and
  the mod shot update; both outside game locks, with a debug assertion that no game lock is held at the call,
  added to the hub if it has none), the baked `hit_filter` table read in the collision-list hook, plus the atomic
  off byte, the debug pure check (every 64th call on a fresh instance), and the
  informational counter. Offline: `test_bh_pure.cpp`.
- **Game checks (owed after P4, with the user's OK and the test lock):** boot check; a Lua-free test mod with a baked
  `cell_height` that reproduces half-blocks; a `damage_formula` mod that doubles damage, checked on a hit; a trapping
  pure function falling back to the game's value without a stall.

### Stage G: the shared injection pass (still wasm3 only)

- **G1** `bh_wasminject.h` + `tools/hodlib/wasminject.py` (reference) + `hodwasmprep` CLI (same C source, built by a
  new `build_prep.cmd`). Offline: a differential test where C and Python give byte-identical output on the dev
  modules and 10,000 fuzz mutants; validator-after-inject accepts everything the validator accepted before.
- **G2** Switch wasm3 to the injected gas (`d_m3HasGasMetering=0`; the time guard moves to `hod.__gas`; remove two of
  the three gas patches from PATCHES.md). Offline: the existing budget tests (`test_bh_budget.cpp`,
  `test_budgetmeter.py`) re-run. The documented budgets keep their units, and a per-test table of old-vs-new gas at
  stop is recorded.
- **Game check:** boot check, and the existing WASM proof mods (`proof-refectio-wasm`) behave as before.

### Stage C: the compiled tier

- **C1** Build `wamrc.exe` from a pinned WAMR release **source** (2.4.6 or later; source tarball by the proxy
  writer, with sha256 recorded like wasm3's) against `toolchain/.../lib` LLVM 20. If that fails, build LLVM 18.1.8
  from source (hours) or get the user's OK for WAMR's official release binary. Measure its size. Offline:
  `wamrc --version`; compile the dev modules.
- **C2** The AOT runtime in the proxy: AOT loader, runtime common, the Windows platform files and
  `invokeNative_em64.s`, compiled as C in `build_proxy.cmd` with `WASM_ENABLE_AOT=1`, `WASM_ENABLE_INTERP=0`,
  `WASM_DISABLE_HW_BOUND_CHECK=1`, `WASM_DISABLE_STACK_HW_BOUND_CHECK=1`, no libc-builtin, no WASI, no thread manager,
  no shared memory, SIMD and ref-types off (macro names from `config.h`, to confirm). **Local patch W2:** remove
  `thread_stack_boundary` (TLS) and make `os_thread_get_stack_boundary` read `GetCurrentThreadStackLimits` each call
  (already an allowed import); make code pages RX after relocation. `check_proxy.ps1` additions: TLS still 8 bytes,
  no `AddVectored*`, **no new `.CRT$XC*` entries** (static constructors), new imports listed (`VirtualProtect`,
  `VirtualAlloc`/`Free` if not already present). Offline: a host test loading the dev modules' `.aot`, running the
  budget tests on both tiers, and asserting **the same gas at stop on both tiers** for every test.
- **C3** Mod Loader: run `hodwasmprep` + `wamrc` at Start, the cache, `aotcache.txt`, pruning, and the installer
  refusing `.aot/.o/.dll/.exe` in a `.hodmod`. Offline: `test_aotcache.py` (key changes on every input; a tampered
  cache file → wasm3 fallback, logged).
- **C4** Pure instances on the AOT tier (same pool; the pool's 16 instances share one loaded AOT module).
- **Game checks (with the user's OK and the test lock):** boot check of the C2 proxy with **no** WASM mods enabled
  (the AOT code is idle), then with one compiled mod; a gas-exhaustion mod and an OOB mod on the compiled tier, both
  failing closed with the game running on.

### B: benchmarks

- **B1** Offline host benchmark (`bench_tiers.cpp`): the same prepped module on wasm3 and on AOT, plus Lua 5.4 running
  the same algorithm. Workloads: integer loop (CoreMark-like), f64 shot paths, a 64-entry A* on a 32×32 grid, and a
  host-call-heavy loop (1,000 `hod.*` stubs).
- **B2** Measure the AOT frame sizes against the 512-depth / 256 KB headroom rule.
- **B3** Measure the injected gas overhead (prepped vs raw, wasm3 own gas vs injected).
- **B4** Optional, dev only: wasm2c + clang as a "native ceiling" line in B1.
- **B5** **In-game benchmark mod** (`proof-bench-tiers`): three scripts with the same work (Lua / WASM on wasm3 / WASM
  compiled), run from a debug key for 600 frames each. They log per-frame handler CPU (the engine's existing
  QueryThreadCycleTime numbers) and the frame time. Pass mark for shipping the tier: ≥5× vs wasm3 on the compute
  workloads, no frame-time regression with the tier on and mods idle, and no boot or stability change.

---

## 7. Spec additions (v0.WC; merge as the next free version when built)

1. **Compiled tier (optional, local):** a WASM module may run as native code compiled on the player's PC from the
   installed `.wasm`. The `.hodmod` never carries native code: the installer refuses `.aot`, `.o`, `.dll` and `.exe`
   entries. The compiled code is made by the Mod Loader with `wamrc` and kept in a local cache keyed by the prepped
   bytes and the tool versions. The proxy re-derives the key and falls back to wasm3 on any mismatch. Manifest
   `"compile": "auto"` (default) or `"never"`.
2. **Gas by injection:** from the compiled tier on, WASM gas is counted by code the engine injects at load (block costs
   with the existing weight table, the existing units and budgets). It is the same on both tiers, so a mod stops at the
   same gas everywhere. The time guard runs at gas-slice refills (1/64 of the budget). Call depth is capped at 512 on
   wasm3 and at `min(512, 128 KB ÷ worst native frame)` on the compiled tier (≥64, else no compile). Mods should keep
   recursion under 64.
3. **Pure functions** (`behaviour.pure`): kinds from a fixed engine list. Numbers in, numbers out. No reachable
   imports, no global writes except the stack pointer, no `memory.grow`, data segments read-only (checked stores),
   a ≤4 KB shadow stack reset and zeroed per call. Run on a fixed pool of 16 instances per module, never under a mod
   lock. Live calls only at the kind's lock-free site; inside game locks only baked tables exist. 1e6 gas per call.
   Answers `default` on failure; a failure turns the function off and the mod fails closed at its next queued point.
   Baked at load where the kind says so. WASM only.
4. First kinds: `cell_height` (bake only), `stat_curve` (bake only), `hit_filter` (bake only), `damage_formula`
   (live), `shot_path` (live).
5. Debug: the pure check (every 64th call re-run on a fresh instance); the debug overlay shows the tier per module
   ("compiled" / "wasm3: <why>") and pure-call counts.

## 8. Open questions and what I couldn't verify

- **Unverified:** WAMR on clang `x86_64-pc-windows-msvc`; `wamrc` against LLVM 20; a `wamrc` stack-usage output
  (without it the compiled tier can't set a safe depth cap, so no module would compile); `wamrc.exe` and AOT-runtime sizes
  on x86-64; `AOT_CURRENT_VERSION`'s value and mismatch behaviour (`check_machine_info` does refuse a wrong target);
  whether AOT checks `cur_exception` after every native call on Windows (we don't rely on it); fast JIT's C++
  statics; `wasm_runtime_terminate` on AOT code from another thread (not needed with injection); WAMR's memory-grow
  cap API name; Lua 5.4 figures (none found).
- **Decisions for the user:** shipping `wamrc.exe` (§6); none else. The pure kinds' call sites are proxy-writer design
  inside this doc's rules.
- **Not done:** no code downloaded or run; no binaries measured.

## Sources (read 2026-11-30)

- WAMR: `README.md`, `doc/build_wamr.md`, `doc/perf_tune.md`, `doc/xip.md`, `wamr-compiler/README.md`,
  `wamr-compiler/main.c`, `core/iwasm/fast-jit/iwasm_fast_jit.cmake`, `product-mini/README.md`,
  `core/iwasm/include/wasm_export.h`, `core/iwasm/aot/aot_runtime.h`, `core/iwasm/aot/aot_loader.c` (first part),
  `core/iwasm/compilation/aot_emit_function.c` and `aot_emit_control.c` (first parts + summary),
  `core/shared/platform/windows/win_memmap.c`, `win_thread.c`, `platform_internal.h`,
  `core/iwasm/common/wasm_runtime_common.c` (first part), `build-scripts/build_llvm.py`, at
  https://github.com/bytecodealliance/wasm-micro-runtime (main); releases page (2.4.6, 2026-11-17); wiki
  https://github.com/bytecodealliance/wasm-micro-runtime/wiki/Performance
- wasm3: https://github.com/wasm3/wasm3 README and `docs/Performance.md`
- Frank Denis, https://00f.net/2021/02/22/webassembly-runtimes-benchmarks and
  https://00f.net/2023/01/04/webassembly-benchmark-2023/
- Benchmarks Game fannkuch-redux: https://benchmarksgame-team.pages.debian.net/benchmarksgame/performance/fannkuchredux.html
- w2c2 README (https://github.com/turbolent/w2c2), WAVM README, WABT README
- This checkout: `RESEARCH_WASM_RUNTIME.md`, `BEHAVIOUR_API_SPEC.md` (§2, §8, v0.4-v0.6, v0.14-v0.16, v0.21 H, CH-4),
  `COMPILED_MODS_TO_LUA_PLAN.md` (§2, §5), `tools/hodproxy/behaviour/wasm3/PATCHES.md`, `vendor/flags.txt`, `bh_wasm.h`,
  `tools/hodproxy/tests/harness/build_proxy.cmd`, `check_proxy.ps1`

## 9. C1 and the offline benchmark: results and verdict (2026-12-01, Opus; the user OK'd the WAMR download)

**Status of the plan:** done are the design (ee3e2ab, ccc5ecb), B5's first half (a34d06c: Lua vs wasm3), **C1**, and
**B1-B3 offline** (this section; `tools/wasmtier_bench`). Not started: P1-P4, G1-G2, C2-C4, B4, and the in-game B5
compiled variant. In-game B5 needs C2's AOT runtime in the proxy, which is the proxy writer's.

**C1 (done).** `wamrc 2.4.6` builds from the release source (github.com/wasm-micro-runtime/wasm-micro-runtime, formerly
bytecodealliance; tag `WAMR-2.4.6`, sha256 `6a8de3f74671a72698b4bd61a96c1ce8966db077b2adad7b720757cfd9caff62`) against
the repo's **LLVM 20.1.8**. No LLVM 18 build is needed. The prebuilt LLVM CMake package needs two shims (an empty
`LibXml2::LibXml2` target, and the DIA SDK path), recipe in `tools/wasmtier_bench/README.md`. **Size: 60.5 MB, 22.9 MB
zipped**; the release would grow by about 23 MB compressed. The official Windows zip is 20.7 MB. `--stack-usage=<file>`
exists (§3.1's "to verify"). It compiles the 11.4 KB benchmark module to a 22.7 KB `.aot` in 139 ms.

**B1 (offline, `bench_tiers`).** Same module and stubs on the engine's patched wasm3 and on WAMR AOT, configured as
C2: software memory and stack bounds checks, no interpreter, libc or WASI. The gas cost is measured with a gasified
copy of the module (a stand-in for G1's pass). Net µs per frame, checksums equal on every tier:

| window | wasm3 (gas armed, as the engine) | AOT gasified | speed-up |
| --- | --- | --- | --- |
| math | 61.6-62.0 | 9.2 | **6.7x** |
| array | 24.3-24.5 | 0.7 (1.3-1.4 without gas: noise and code layout) | **17x or more** |
| div | 1.8 | 0.2 | **9x** |
| calls (2,000 host calls) | 13.8 | 22.1 | **0.6x** (WAMR's native-call wrapper: about 4 ns more per call) |
| all | 99-104 | 32 | 3.2x (offline stubs; in the engine, `hod.get` itself dominates the calls part) |

**B2.** The deepest AOT native frame is 360 bytes; at 512 calls deep that's about 184 KB, inside the 256 KB rule.
**B3.** Per-iteration gas costs AOT about +40% on `math`, with its counter in linear memory (a wasm global should be
cheaper). **On wasm3 the same injected gas is +41% over its built-in metering** (87.5 vs 62 µs). This weighs against
G2 as written: switching wasm3 to the injected gas slows tight loops by about 40%. Decide G2 with this number
(option: inject only for the AOT tier, and keep wasm3's built-in gas with the same units).

**New finding for C2 (local patch W3, design for the proxy writer):** wamrc's default code model needs the AOT code
below 2 GB (`IMAGE_REL_AMD64_ADDR32`). WAMR's Windows `os_mmap` ignores `MMAP_MAP_32BIT`, so in the game's
large-address-aware, ASLR process the load fails ("relocation truncated to fit"). `--size-level=1` doesn't help, and
`--size-level=0` fails in 2.4.6 ("resolve symbol aot_func_internal#0"). Patch W3: `os_mmap` with `MMAP_MAP_32BIT`
reserves with `VirtualAlloc(hint)` from 0x10000000 upward in 64 KB steps below 2 GB and returns NULL when nothing is
free. The loader's own fallback then maps normally and the load fails closed (logged, wasm3). A C2 host test must
load the dev modules' `.aot` in a large-address-aware test program (bench_tiers avoids the issue with
`/LARGEADDRESSAWARE:NO`, which the game can't use). `check_proxy.ps1`: no new imports (VirtualAlloc already counted).

**Verdict against the user's bar (ship wamrc if B5 >= 2x vs wasm3 and boot checks pass):**
- **Offline, the compute windows pass with a wide margin:** 6.7x, 9x and 17x or more, even with the conservative
  gas stand-in. Host-call-bound handlers get no gain, and are about 8% slower in the engine.
- **Not shipped yet.** The bar names B5 (in-game) and boot checks, which need C2 (with W3) in the proxy, and the user
  said no release for now. The offline result says C2 is worth building. Ship wamrc (+23 MB compressed) when in-game
  B5 confirms >= 2x on `math`/`array` and the C2 boot checks pass.
- Mods mostly calling `hod.*` gain nothing and lose a little. `"compile": "auto"` keeps wasm3 for them only if the
  loader can tell, which it can't today, so the manifest key should stay opt-in per module. That's a spec note for
  §7's key.

## 10. C2 built: the dev AOT tier in the proxy (2026-12-01, Opus, proxy writer)

**Status:** C2 built behind two flags, dev only: compile time `HOD_WASM_AOT=1` (dev builds only; the release
`build.cmd` is unchanged and needs no WAMR source) and run time `HOD_WASM_AOT_DIR=<folder of .aot files>`. wasm3 stays
the default and the fallback. Code: `tools/hodproxy/behaviour/bh_wasm_aot.h`, `bh_wasminject.h`, `wamr/` (README).
Not built: C3 (Mod Loader cache, `aotcache.txt`, the installer refusal), C4, the manifest `compile` key, G1/G2.

**How it differs from §3 (decisions taken building it):**
- **Imports:** the bodies stay wasm3 raw functions. A module still loads through wasm3 (precheck, parse, the same import
  binder, compile = the same validator), so the handlers' signature checks, tables and `m3_GetUserData` are unchanged.
  One WAMR raw native per import name (`wm_aot_tramp`) lays WAMR's arguments out as wasm3's stack and calls the same
  body with the module's wasm3 runtime and WAMR's memory base. `m3ApiCheckMem` reads the tier's memory size.
- **Gas:** only the AOT copy is injected (as §9's B3 suggests): a mutable i64 global exported as `__hod_gas`, charged at
  each function entry and loop head (50 units per op of the region: an upper bound per pass); no refill import, the
  engine sets the entry's budget before a call and host work subtracts from it. **Gas counts differ from wasm3's**
  (B5 offline `all` window: 300,823 vs 702,438 ops for the same work): "the same gas at stop on both tiers" needs G1 on
  both tiers and isn't met. Results (checksums) are identical.
- **Time guard:** at host calls only on AOT (gas ends every loop).
- **Stack:** WAMR's software native-stack check, boundary 128 KB below the entry (the engine asks for 256 KB headroom).
  The shadow stack in linear memory usually runs out first (an OOB trap).
- **Cache key / integrity (dev form of §3.1):** `<folder>\<fnv64 of the gas copy>.aot` plus `.aot.fnv` (FNV-1a 64 of the
  .aot); a mismatch or missing file → wasm3, one log line; a missing .aot also writes the gas copy `<key>.wasm` for
  `wamr/make_aot.py`.
- **W2/W3:** in the proxy's own platform file (`wamr/hod_wamr_platform.c`), WAMR source unpatched. WAMR's loader
  already makes code RX after relocation. `check_proxy_aot.ps1`: TLS 8 bytes, exports unchanged, one new import
  (`GetSystemInfo`), no `.CRT$XC` entries.

**Offline results:** every WASM engine suite (14) passes on both tiers with every test module compiled (one store check
names the exe file and fails only because the AOT test exe is named differently); `test_bh_aottest` covers gas,
host-call gas, OOB, divide by zero, shadow and native stack overflow, a host trap and a tampered .aot. B5 offline
through the real engine path (`proof-bench/offline/engine_aot.cmd --runs 3`, net µs per frame, wasm3 → AOT):
math 61.3 → 6.7 (**9.1x**), array 24.1 → 1.3 (**18x**), div 1.8 → 0.1 (~18x), calls 103.2 → 120.3 (0.86x), all
195.1 → 128.0 (1.5x); checksums equal. **In-game B5 and the boot checks are the runner's** (check note
`hodproxy_wasm_c2_aot_checks_2026-12-01.md`); the ship rule (>= 2x in-game B5 and clean boot checks) is decided there.

## 11. In-game B5 met; C3 built: the Mod Loader's compile at Start (2026-12-01, Opus, proxy writer)

**In-game B5 (runner 17, C2 dev proxy, the 60 fps cap; `timing_report.py`, cycles per frame net of the idle median, AOT
over wasm3):** math **8.47x** (323.8 -> 40.1 us per frame), array **15.63x** (135.6 -> 10.9), div 10.14x (17.5 -> 3.7),
calls 0.88x (527.6 -> 594.8: host-call bound, the trampoline costs a little), all 1.43x (899.4 -> 625.7); idle 6.2 ->
2.6 us. The ship rule (>= 2x on the compute workloads, user 2026-12-01) is **met**: wamrc ships at the next release.
The in-game numbers are a little under the offline ones (§10: 9.1x / 18x), as expected with the game's cache pressure.
Report: side-session-notes `local_b0e9c068...\runner17\b5_report.txt`.

**C3 built (`tools/hodlib/aotcache.py`; Start hook `start_aot` in `tools/modloader/modloader.py`):**
- **At each Start**, every WASM script of the start's behaviour mods (`<feature root>\behaviour\<mod>\<script>.wasm`)
  goes through `hodwasmprep` (the proxy's precheck + gas pass, §10; it prints the key: FNV-1a 64 of the gas copy, the
  proxy's own key) and `wamrc` (the C2 flags, 30 s per run) into `<key>.aot` + `<key>.aot.fnv`, the files the C2 proxy
  already checks. `HOD_WASM_AOT_DIR` names the cache for that start (an earlier start's value is never passed on).
- **No work when nothing changed:** `index.json` keys an entry by the sha256 of the script's bytes, both tools' file
  sha256 (the injector and the wamrc version), the AOT runtime name and the flags; the entry's key and .aot hash are
  reused while its .aot and .aot.fnv still hash the same. A cached .aot (or .fnv) that no longer matches is logged,
  deleted and compiled again; a failed prep or compile leaves the script on wasm3 with one note in Start's summary
  ("compiled WASM tier: <mod>/<script>: <why>: runs on wasm3"); never a refused start. A refusal or compile error is
  remembered in the index (not tried again until the script or a tool changes; a timeout or a tool that did not start
  is tried again at the next Start), and one
  Start compiles for at most 120 s (later scripts wait for a later Start). No tools found: quietly wasm3.
- **`aotcache.txt`** (rewritten each Start while the tools are there, empty with no WASM script): `<mod> <script> <key>
  <aot fnv64> -` per compiled script. The depth cap
  field of §3.1 is "-": the C2 tier checks its native stack itself (§10). The proxy still decides from its own key and
  the `.aot.fnv` (a stale or tampered file: wasm3, one log line; `test_bh_aottest`); reading `aotcache.txt` in the proxy
  instead of the side file is left for the release build, which keeps the same trust model (§3.4).
- **Where:** `tools\modloader\loader_data\aotcache` (portable with the tools, never `%LOCALAPPDATA%`, never the game
  install; git-ignored and skipped by `make_package.py` / `build_exe.py`). Pruned at each Start: entries unused for 30
  days and their files, and cache files no entry names that are that old (a dev proxy's gas copies).
- **Tools:** `tools\bin\wamr\hodwasmprep.exe` + `wamrc.exe` (where the release will put them: not placed yet), else the
  dev builds (`tools\hodproxy\tests\harness\out\hodwasmprep.exe`, `work\wamr_build_2.4.6\wamrc.exe`).
- **Install refusal:** `hodmod.Patch` refuses a `.hodmod` holding any `.aot`, `.o`, `.dll` or `.exe` entry, any case:
  "patch holds native code: ...". Game modules too (user 2026-12-01: no game .dll is distributed): player, enemy and
  shot modules are made on the player's PC from their own DLC (modpackage `make` kinds), never carried; only a test
  fixture in `test_nathan_mod.py` still carried one (now a `make` entry). None of the checkout's 88 `.hodmod` files is
  refused.
- **The variable:** each start sets `HOD_WASM_AOT_DIR` only when a script was compiled, and drops any value from the
  Mod Loader's own environment (a developer's manual folder too: launch the dev proxy by hand for that). The proxy
  skips the tier when the folder path is near MAX_PATH (bh_wasm_aot.h); the tools folder's usual paths are far below.
- **Not done here:** the manifest `"compile": "never"` key (§3.1 step 2; no manifest field yet), C4, the release
  build of the proxy with the AOT tier, and placing the two tools in `tools\bin\wamr` (release packaging; the frozen
  Mod Loader exe's tool path to check then).
- **Offline:** `tools/hodlib/test_aotcache.py` (40 checks: the index key changes with each input; reuse with no prep
  run; a changed script; a new wamrc; a tampered .aot compiled again; a tampered .aot whose compile fails removed with
  no line and a "runs on wasm3" note; the failure remembered until a tool changes (a tool that does not start is not); a disagreeing .fnv; a damaged index
  and malformed entries; the compile budget; pruning; the Start hook and the env; the install refusal, game .dll
  modules allowed; one real module through the dev hodwasmprep + wamrc).

## 12. Release packaging of the compiled tier (2026-12-01, Opus, proxy + release-packaging writer)

The next release ships C2 + C3 (scripts ready; no release built, no version bump):
- **Proxy:** `tools/hodproxy/build.cmd` builds with `HOD_WASM_AOT=1` and WAMR's AOT runtime (`behaviour/wamr/build_wamr.cmd`,
  the W2/W3 platform file, the flags of §6 Stage C), the same as `tools/hodproxy/tests/harness/build_proxy_aot.cmd`. WAMR's
  runtime files are vendored unchanged in `behaviour/wamr/src` (`vendor_wamr.py`: 68 files, 1.5 MB, from the tarball
  with the sha256 of §9), so a release worktree needs nothing outside git; `__FILE__` maps to `wamr`. `build.cmd
  [out] [objects]` builds elsewhere for checks. `tools/hodproxy/tests/harness/check_release_proxy.ps1`: TLS 8 bytes, exports
  unchanged, one import beyond the plain engine build (`GetSystemInfo`), no `AddVectored*` / console handler, no
  `.CRT$XC` in the 29 WAMR objects, leakcheck clean. +109 KB (1,944,576 bytes vs 1,835,520).
- **Tools:** `tools/bin/wamr/` (aotcache.py's first choice; in a package `HoD Editor Files\tools\bin\wamr`) gets
  `hodwasmprep.exe` (built fresh) and `wamrc.exe` from `tools/build_exe.py build_wamr_tools` (`--wamrc` or
  `work/wamr_build_2.4.6`, also the main checkout's from a release worktree; version 2.4.6 and leakcheck checked).
  `behaviour/wamr/build_wamrc.cmd` (+ `wamrc_shims.cmake`) rebuilds wamrc with C1's recipe and `/d1trimfile` (C1's exe
  named the checkout path in an assert string; the trimmed one compiles byte-identical `.aot` files). Notices next
  to them: WAMR-LICENSE.txt, LLVM-LICENSE.txt, zydis/zycore (MIT, compiled into wamrc's runtime part), README.txt;
  NOTICE.md lists WAMR and LLVM. `make_package.py` refuses a package without the five files. **+23.0 MB zipped.**
- **Fallback (packaged layout, offline):** no `tools\bin\wamr` or one tool missing: "hodwasmprep / wamrc not found:
  every WASM script runs on wasm3"; a broken wamrc or hodwasmprep: "<mod>/<script>: wamrc did not run (OSError): runs
  on wasm3". The proxy without `HOD_WASM_AOT_DIR` runs wasm3 only.
- **Still to confirm with a full build:** `build_exe.py` + `make_package.py` end to end (the frozen exe's `_ROOT` is
  `HoD Editor Files`, so `tools\bin\wamr` resolves as in the checkout), and the release proxy's boot check in game.

## 13. The manifest `compile` key built; C4 blocked on Stage P and G1 (2026-12-02, Opus, proxy writer)

**The `compile` key (§3.1 step 2, §7.1), built:**
- **Manifest:** a `behaviour.scripts` entry with `"wasm"` may say `"compile": "auto"` (the default) or `"never"`.
  Anything else, or the key on a Lua script, is refused when the mod is read (`behaviourmod.parse_block`, so
  `hodtools check` and install say it). `HODMOD_REFERENCE_FOR_AI.md` (the `scripts` row) documents it.
- **behaviour.txt:** each `"never"` script gets a `nocompile <script id>` line after the script lines
  (`behaviourmod.manifest_text`; the lines count toward the 4096 bytes, so 16 long never-ids at every other limit are
  refused at check time, like any other overflow).
- **Proxy (`bh_loader.h`):** `nocompile <id>` must name a `wasm` line above it (else the mod is refused: "nocompile: no
  wasm line above names it"; twice is harmless). `wm_load(..., aot=false)` skips `wm_aot_attach`, so the script stays
  on wasm3 **whatever the cache holds**, and logs once "AOT: compile never (its manifest): runs on wasm3". This side is
  needed because the proxy finds an `.aot` by the content key alone: a script switched to `"never"` without a byte
  changed, or one whose bytes another mod's `"auto"` script shares, would otherwise still load a cached `.aot`.
- **Mod Loader (`aotcache.start_scripts`):** reads the same `nocompile` lines from each mod folder's behaviour.txt
  and leaves those scripts out of prep and compile (no work, no `aotcache.txt` line). A start whose only WASM scripts
  are `"never"` sets no `HOD_WASM_AOT_DIR`.
- **Compatibility:** an older proxy refuses a mod with a `nocompile` line ("unknown line"). The proxy and the Mod Loader
  ship together; no mod in the checkout uses the key.
- **Offline:** `test_behaviourmod.py` (`compile_key`: parse, the line, refusals, the 4 KB limit), `test_aotcache.py`
  (a nocompile script left out; only never scripts: no folder), `test_bh_loader` (`nocompile` parse cases),
  `test_bh_aottest` AOT build with a made `.aot` (compile never: wasm3, logged, golden result).
- **Owed in game (user's OK, the test lock):** the boot check of the next proxy build first; then one WASM mod with
  `"compile": "never"` beside one with `"auto"`: the log shows "compile never" for the first and "compiled tier" for the
  second.

**C4 (pure instances on the AOT tier): not built; it can't be yet.** C4 puts the pure pool (16 instances per pure
module) on the compiled tier. But the pool doesn't exist: Stage P (P1 the pure validator profile, P2 the pool) was
never built, and neither was G1 (the shared injection pass with the pure store check that P1/P2 need, §6). There
are no pure kinds, no `behaviour.pure` manifest block and no call sites (P3/P4). A second reason to wait: **gas
differs by tier today** (§10: the AOT copy counts its own injected gas, about 0.43x wasm3's for the same work), and
the depth cap may too (§3.2). A pure function must answer the same on every machine (§4.3). With a fixed 1e6 gas cap
and "failure → `default`, function off", a call near the cap would answer differently for a player whose script
runs on wasm3 (no wamrc, a failed compile, `"compile": "never"`) than for one on AOT. So the pool has to run **one
gas** on both tiers: the injected copy on wasm3 too (G1's pass, wasm3's own metering ignored for pure instances),
before any instance goes on AOT.

**Order:** G1 → P1 → P2 (the pool, wasm3) → C4 (the same pool on AOT) → P3/P4 (kinds and call sites). Doing C4 inside
P2 costs little, so the P2 writer should build the pool tier-aware from the start:
- **One loaded module, 16 instances:** `wasm_runtime_load` once from the `.aot` bytes (kept alive as long as the
  module, as `aot_bytes` is today), then 16 `wasm_runtime_instantiate` + 16 `wasm_runtime_create_exec_env`. The code
  is shared; each instance has its own memory and globals, so `__hod_gas` is per instance (read through each
  instance's `wasm_runtime_get_export_global_inst`). Each exec_env is used by one thread at a time (the CAS claim),
  and W2 reads the stack limits per call, so no TLS is involved.
- **Imports:** a pure module reaches no `hod` import (P1), so none of `wm_aot_tramp`'s binding is needed. The link has
  only the gas import, or none if the pass inlines gas as a global (as the AOT copy does now).
- **Fallback, all or nothing:** a key/hash mismatch, a load error, or any of the 16 instantiations failing puts the
  **whole pool** on wasm3 (one log line). Never a mixed pool: tiers may differ in speed only. Too little memory for 16
  wasm3 instances stays a load error that fails the mod closed (§4.3). `"compile": "never"` on the script keeps its
  pool on wasm3 too.
- **Per call:** reset `__stack_pointer`, the gas global and the depth global, and zero the 4 KB stack region, through
  the instance's memory base (`wasm_runtime_addr_app_to_native`) on AOT, through `m3_GetMemory` on wasm3.
- **Tests owed with it:** P2's 32-thread x 1e6-call stress on both tiers, with results equal to a single-threaded
  wasm3 reference; and a module near the gas cap that stops at the same call on both tiers.

## 14. G1, Stage P and C4 built: pure functions on both tiers (2026-12-02, Opus, proxy writer)

**G1, the shared injection pass (`bh_wasminject.h`, reference `tools/hodlib/wasminject.py`):**
- `wasm_inject(bytes, len, pure, ...)`: normal mode (the C2 AOT copy) is unchanged byte for byte, so existing `.aot`
  keys stay valid (0 differences over the 24 dev modules). Pure mode adds `__hod_depth` (an i32 global: +1 at each
  function entry, `unreachable` past 64, -1 at every exit; the body is wrapped in one `block` so every exit passes
  the decrement) and checks every store against the window `[SP_init - 4096, SP_init)` of the first defined global
  (wasm-ld's `__stack_pointer`, exported as `__hod_sp`); a module with no such global traps on every store. A data
  segment inside the window is refused.
- `hodwasmprep [--pure]` runs the pass as a command (the Mod Loader's prep). The differential test
  (`test_wasminject.py`, C side `tools/hodproxy/tests/harness/test_bh_inject.cpp`): 26 dev modules plus 10,000 fuzz mutants,
  3,545 accepted by the precheck, all 7,090 outputs byte-identical between C and Python, the same refusals, and the
  precheck accepts every output.

**P1, the pure profile (`bh_wasmpure.h` `wasm_pure_check`; Mod Loader copy `tools/hodlib/wasmpure.py`):** over the
static call graph from the export (`call_indirect`: the whole table): the export's signature is
its kind's, no import is reachable, no `global.set` but the stack pointer (the first defined global, a mutable i32
whose `i32.const` start is above 0: exactly what the injection pass recognizes and the pool resets), no `memory.grow`,
no start function, no export name with a NUL byte, initial memory at most 8 pages with the stack pointer inside it,
and at most 64 parameters + locals per reachable function (so 64 frames fit wasm3's 256 KB pool
stack and the compiled tier's native stack alike: the depth and gas caps decide every stop on both tiers). Stores are confined by
G1, so data and the heap are read-only (a static counter's store traps at its first call).

**The kinds (`kPureKinds`, `wasmpure.KINDS`):** only `damage_formula` is live; the others are declared and refused at
load ("not yet", with the reason), since each needs a game fact or a call site we don't have:

| Kind | Signature | Range | Status |
| --- | --- | --- | --- |
| `damage_formula` | (f64 amount, i32 element bits, i32 status bits) -> f64 | 0 .. 1e9 | **live:** `ev_hurt`, players only, after the damage rules, before the hurt chain |
| `cell_height` | (i32 x 0-14, i32 y 0-15) -> i32, baked | 0 .. 16 | not yet: collision_shapes v1 takes only empty / full / half columns |
| `stat_curve` | (i32 stat 0-15, i32 level 1-99, f64 scale) -> f64, baked | ±1e9 | not yet: the stat hooks don't read the player's level |
| `hit_filter` | (i32 0-255, i32 0-255, i32 0-7) -> i32, baked | 0 .. 1 | not yet: the collision lists' attacker / target kinds are not established |
| `shot_path` | (f64 ×4) -> (f64, f64) | ±1e9 | not yet: two results need multi-value (not WebAssembly 1.0) |

`damage_formula` takes the inputs `ev_hurt` has (amount, `bits & 0x1FE0`, `bits & 0xE000`), not §4.4's sketch
(attacker/target stats), which would need reads the hurt site doesn't make.

**P2/P4, the pool and the live call (`bh_pure.h`):**
- **Manifest:** `behaviour.pure: [{"id", "script", "export", "kind", "default"}]` (0-8; `default` "native" or a number
  in the kind's range) -> behaviour.txt `pure <id> <script> <kind> <default> <export>` after the script and
  nocompile lines. The Mod Loader refuses a bad entry, an unavailable kind and a profile failure when the mod is read
  (`behaviourmod.parse_pure`, `check_files`); the proxy checks it all again (`bh_loader.h manifest_pure`, `pure_load`).
- **Load** (after the mod's WASM scripts): per script, the pure copy and a pool of **16 instances**, all at once,
  booked in the mod's 16 MB (initial memory at most 8 pages); too little memory refuses the mod. wasm3 instances
  link every import to a trapping stub and never arm wasm3's own gas: **the injected gas (1,000,000 units a call)
  and depth (64) decide every stop on both tiers.**
- **A call** (any worker, no lock, never under a mod lock): a CAS claim over the 16 (all busy: `SwitchToThread`, no TLS,
  no thread-id keying), reset SP, gas and depth, call, zero the 4 KB window, release. Less than 192 KB of native stack
  left: the default, not a failure.
- **A failure** (a trap, the gas cap, the depth cap, a NaN or infinite answer): that call answers the default, the
  function is off (an atomic byte the hot path reads), and the mod fails closed at its next queued point (`ev_drain`
  -> `pure_drain` under the mod's lock, which logs). A finite answer out of range is clamped. Debug mods: every 64th
  call runs again on another instance and must give the same bits; a call past 75% of the gas is logged once. Live
  calls are counted per function.
- **`ev_hurt`:** with a live `damage_formula` anywhere, `ev_wants(EV_HURT)` is true; each mod that is on, in load
  order, applies its functions to the amount so far. A failed or skipped call answers the default ("native": the
  amount unchanged).

**P3, baking:** a bake kind is called at load for every input of its domain (at most 2^20) and kept as a table
(`pure_baked`); the machinery is tested through the tests' `test_kinds` switch only, since no bake kind is live.

**C4, the pool on the compiled tier:** with the tier on and the script not `"compile": "never"`, the Mod Loader preps
the script a second time with `hodwasmprep --pure` (its own index entry; `aotcache.txt` names it `<script>+pure`) and
compiles it. The proxy loads that `.aot` once (`aot_read_key`; the same key and `.fnv` check) and instantiates it 16
times (the code shared; each instance its own memory, globals and exec env). Anything short of all 16 puts the
**whole pool** on wasm3 with one log line. `wm_aot_tramp` refuses a call from a pure instance (null user data).

**Offline results:** `test_bh_pure` (run_all's `pure`, 112 checks; `run_aot.sh pure`): the profile refusals, native-bit
answers for 2,000 calls, the window zeroed after calls, the gas cap (spin stops at n=2100 on both tiers, 760,550 gas
left after spin(500) on both), the depth cap (n=62 on both), trap / NaN / static-store failures, the drain, the debug
check and warning, the three bake kinds, the manifest lines, `ev_hurt` end to end, and **32 threads × 1,000,000
calls with every answer equal to the single-threaded reference** (4.8 s on wasm3). The AOT build with a made `.aot`:
115/115, the pool on the compiled tier, the same stops as wasm3, and a tampered `.aot` falls back as a whole pool with
the same answers. All 22 suites pass; `test_behaviourmod` 386, `test_aotcache` 55 (with a real `--pure` compile under
the proxy's key).

**Known limits:** the release's `tools/bin/wamr/hodwasmprep.exe` predates `--pure`; until the next release rebuilds it,
a pure script's copy fails prep (one log line, "runs on wasm3") and its pool runs on wasm3. An older proxy refuses a
mod with a `pure` line ("unknown line"); the proxy and the Mod Loader ship together.

**Owed in game (user's OK, the test lock):** the boot check of the next proxy build first; then a `damage_formula` mod
that doubles damage, checked on a hit; one whose function traps on some hit (the default answered, no stall, the mod
off at the next drain, logged); and, with the compiled tier on, the log line "AOT: pure pool <script> on the compiled
tier (16 instances)".

## 15. The other four kinds: game facts, `stat_curve` live, `shot_path`'s form (2026-12-03, Opus, proxy writer)

Status: **`stat_curve` is live** (beside `damage_formula`); `cell_height`, `hit_filter` and `shot_path` stay refused
"not yet", each with its new reason below. The table in §14 is updated by these rows:

| Kind | Signature | Range | Status |
| --- | --- | --- | --- |
| `stat_curve` | (i32 stat 0-15, i32 total 0-1023) -> f64, baked | ±1e9 | **live:** the stat getters and the status summary, before the modifiers |
| `cell_height` | unchanged | 0 .. 16 | not yet: needs collision_shapes v2 (plan K10) |
| `hit_filter` | unchanged (the arguments' meaning settles with the census) | 0 .. 1 | not yet: an in-game census of the request flags is owed |
| `shot_path` | (f64 t, f64 p0, f64 p1, f64 p2, i32 axis 0/1) -> f64 | ±1e9 | not yet: the call site is designed below but not built |

### 15.1 `stat_curve`: the game has no levels, so the curve takes the game's total

**Fact:** Harmony of Despair has no character levels and no EXP. The save's per-character rows hold none
(`MOD_SAVE_DATA_DESIGN.md` 8a.1: the online profile builder 82477D00 copies exactly seven rows per character, none a
level), and base LCK never grows (`LUCK.md`). §4.4's `(stat, level, base)` therefore can't be built: no stat hook can
read a level, because there is none.

**Decision (Opus):** the curve's input is the game's own total for that stat, the value the getter has just computed.
A curve over the total can do what modifiers can't (they are linear: `value * scale + add`): diminishing returns, caps
with a soft knee, a table. The scale argument is gone (a baked kind can't take a free f64).

- **Signature:** `(i32 stat, i32 total) -> f64`, baked over stat 0-15 x total 0-1023 (16,384 inputs, about 16,000
  calls at load). The stat numbers are the modifiers' (`bh_rules.h` ModStat): 2 STR, 3 INT, 4 DEF, 5 LCK, 6 ATK. Only
  these five are asked; the rest of the domain is baked and never read.
- **Call site:** `features.h` `behaviour_stat_after`, the shared tail of the five stat getters (r3 the player object,
  f1 the game's total): STR 82452658, INT 824526D0, physical DEF 82451AA8, LCK 822300F0, a weapon's physical attack
  824519C8 (which already holds STR's share). Also the status summary 8245D9A0 (the shown STR, each hand's ATK, DEF,
  INT), as the modifiers already are. Players only (the engine's player handle for r3).
- **The answer:** with `n = floor(total)` and `frac = total - n`: `T[n] + (T[n+1] - T[n]) * frac` (n < 1023), else
  `T[n]`; a total below 0, at 1024 or above, or NaN is left as it is. Every mod that is on, in load order, each on the
  total so far; **then** the modifiers (`bh_events.h` `ev_stat_chain` = `ev_pure_curve` + `ev_modifiers`). Answers are
  clamped to ±1e9 at the bake.
- **Threads and locks:** the getters run on any thread, DEF and LCK also inside the collision lock (incoming damage,
  `COLLISION_LOCK_ANALYSIS.md` §2). A baked answer is a table read: no WebAssembly call, no lock, no allocation. The
  counter `g_pure_curve` (counted only once a function's table is baked) lets the getters skip the walk when no mod
  has a curve.
- **Not checked in game yet:** whether 824519C8 calls the STR getter internally (then the STR curve is inside the ATK
  total before the ATK curve), and the summary's shown values against the getters'. Owed (HOD_PROXY_START_HERE).

### 15.2 `hit_filter`: what the collision lists really compare

Read from the recompiled code (`recomps/wrexxial/HarmonyRecomp/generated/default`, harmonyrecomp_recomp.16.cpp:
sub_823C4C40, sub_823C4EC8, sub_823C5098). Statically settled:

- **A request record** (823C4C40: r3 shape, r4 flags, r5 a byte, r6 source handle, r7 owner handle, r8): `+4` flags
  (r4), `+8` byte (r5), `+12` the shape, `+16` r6 (the source handle), `+20` r7 (the owner handle), `+24` r8. The
  query's own request (823C5098's r5) has the same layout.
- **Who is the attacker:** 823C5098 (r3 the lists, r5 the querying request, r6 a mode, r7 an owner-handle filter)
  calls `823C4EC8(r3 = the querying request, r4 = a listed entry, r5 = the mode)` for each candidate, then 823C5528.
  The listed entry must have `flags & 0x18` (0x8 can be hit, 0x10 guard) or there is no hit, so **the query is the
  attacking side and the listed entry the target**. On the first hit, the query's owner gets `vtable+0x28(owner, 1,
  result)` and the entry's owner `vtable+0x28(owner, 2, result)`.
- **823C4EC8's rules, in order:** no hit when the two `+16` handles are equal, when the query's `+20` is the entry's
  `+16`, or the entry's `+20` is the query's `+16`, each test only for a non-zero handle (nothing hits itself, its
  owner or its own shots). Then, per flags
  word: bits 0-2 are categories, bits 24-27 a mask of categories the record ignores, bits 30-31 the side
  (`flags & 0xC0000000`), bits 3-4 the hittable/guard pair. If the entry's categories are not all ignored by the
  query, the mode bits (r5: 0x1 ... 0x80) decide by side, comparing it to 0x80000000 and 0x40000000; two of them look
  up the entry's owner in the handle table (`[0x8291D9F0] + 0xAC`, 16-byte entries) and test its entity `+8` bit 0x20.
  Otherwise the entry needs a hittable/guard bit and `query categories & ~entry ignore-mask` non-zero.
- **Known values:** the held shield's guard registers `0x80000010` (`features.h` behaviour_guard_shape); enemy hurt
  records carry 0x8 and not 0x2 (the Familiars filter, `bh_boxes.h`); 0x1 body, 0x2 an attack (`FIELD_CATALOGUE.md`).
  Of the 228 register/query calls in the recompiled code, 82 registrations pass the collider's `+0xB0` word (set at
  run time) and most of the rest build the flags with `lis` + `ori` (0x40000000 at 8 sites).

**What stays open, and why the kind is not wired:** the game has no "attacker kind / target kind" numbers. It has
these flag words, and the values each object kind (player body, player weapon, sub-weapon shot, enemy body, enemy
melee, enemy shot, guard) uses are mostly set at run time. Without that table a mod could only filter on raw bits nobody
has named. **Owed: an in-game census** (a dev build, not built yet): at 823C4EC8, record each distinct tuple (query
flags, entry flags, mode, query owner's `+8`, entry owner's `+8`) into a fixed lock-free table, and log the table from
the frame tick, never inside the collision lock. Play: whip and a sub-weapon on an enemy, an enemy's melee and shot
on the player, a shield guard.

**The shape once the census names them** (to confirm then): attacker kind and target kind = one byte each from a
flags word, `((flags >> 24) & 0xC0) | (flags & 0x1F)` (the side, then the five role bits); the third argument (0-7)
from the census (the owners' entity kinds are the likeliest). The site is a hook after the game's own 823C4EC8 (above
`hubcore::request_guard`, order 10): when the game says hit and the baked table says 0, answer 0. It only ever
removes a hit, never adds one, and costs one table read inside the collision lock.

### 15.3 `cell_height`: blocked on collision_shapes v2, not on a fact

The probes already answer any mask: `collshapes.h` `build_shape` keeps per-pixel run tables (top, bottom, left,
right) and the four probe ports read them. What limits v1 to empty / full / top-half / bottom-half columns is the
**stand-in code** every other caller of the cell read 823C31D8 gets: code that classifies cells itself (82454AA8,
82456150, the enemies' edge checks) sees a stock code per column, and stock codes have only those profiles (and the
slopes: `offset + x / 1, 2 or 4`). A `cell_height` today could only produce masks a mod can already write. It becomes
useful with v2 (free heights: `COMPILED_MODS_TO_LUA_PLAN.md` K10, RE of those callers, Opus), which is its own task.
Its reason now says so.

### 15.4 `shot_path`: two calls with an axis argument (decision, Opus)

The kind has two answers (dx, dy). The choice was between multi-value results, a packed result and two calls:

- **Multi-value: no.** It isn't WebAssembly 1.0: the validator refuses it on both sides (`bh_wasmcheck.h` and
  `wasmcheck.py`: "more than one result (multi-value) is not MVP"), and the pure profile is built on that MVP check.
  Allowing it would change the validator for every script, not only pure ones.
- **Packed (two f32 in one i64 or f64): no.** It loses precision (24-bit mantissas: about 1/16 px past 100,000 px),
  needs bit casts in every mod and in the engine, and a NaN pattern in one half would poison the whole answer.
- **A store through a pointer: no.** Pure functions can't store outside the 4 KB shadow window (G1), and the window is
  zeroed after each call.
- **Two calls: yes.** `(f64 t, f64 p0, f64 p1, f64 p2, i32 axis) -> f64`, axis 0 for x and 1 for y. It is WebAssembly
  1.0, one f64 result like `damage_formula` (the pool's result path is unchanged), and full precision on both axes.
  Purity makes the two calls consistent (same inputs, same answer on every tier). The cost is two calls per shot per
  frame: fine on the compiled tier, about 2-6 µs per shot on wasm3 (**guess**, from §5). A failed call (trap, gas,
  NaN) answers the default for both axes that frame and turns the function off, as for `damage_formula`.

**The call site still to build** (a design note first; not done tonight): the declared shots' think thunk
(`features.h` `behaviour_shot_think`, for a mod's `shot` lines: clones of the game's shot modules, which the rules
allow, not base-game AI). Open there: which wrapper fields are the declared shot's position and velocity, whether
(dx, dy) is an offset from the spawn point (the likely choice: no drift) or a velocity, what `t` is (the shot's age in
seconds, summed from the thunk's dt), and where p0-p2 come from (a `path` option on the shot line, or the
`hod.spawn_shot` call). The kind keeps this signature so mods can be written against it now.

**Offline results (2026-12-03):** test_bh_pure 126/126 on wasm3 (the old 112 plus `test_curve`: two mods in load
order, interpolation, the domain's edges, NaN, a mod off, the count; the bake's 16,384 inputs); `run_aot.sh pure`
129/129 with the pools compiled (3 compiled-tier loads, 0 fallbacks); all 22 run_all suites; test_behaviourmod 386,
test_wasmcheck 191, test_wasminject 20,748, test_aotcache 55; the release proxy builds. Two clean Sonnet review rounds.

## 16. `shot_path` live; the hit-flags census build (2026-12-03, Opus, proxy writer)

**`shot_path` is live** (beside `damage_formula` and `stat_curve`). The open points of §15.4, decided (Opus):

- **Which shot:** a shot line's option, so a function is tied to a declared shot (a clone of a game shot module,
  never base-game AI): `option <shot id> path <pure id>` names one of the mod's pure lines of kind `shot_path`
  (refused otherwise, at load); `option <shot id> path_args <p0>,<p1>,<p2>` gives p0-p2 (each within ±1e9; 0,0,0
  without). Enemy lines refuse both. Manifest: a shot's `"path": {"pure": <id>, "args": [p0, p1, p2]}`
  (`behaviourmod._shot_path`, `check_shot_paths`; written as those option lines, at most 47 characters).
  Per-shot arguments from Lua (`hod.spawn_shot`) are left for later; the line's constants serve every shot of the line.
- **What the answer is:** an **offset from where the shot started** (no drift): the position +0x5C/+0x60 read before
  the shot's first update. **t** is its age in seconds, summed from the think's dt (the first frame's t is that dt).
  **Facing:** the x answer is mirrored for a shot whose velocity +0x64 was negative before its first update.
- **The call site:** `features.h` `behaviour_shot_path`, from `behaviour_shot_think` after the template's update (or
  in place of it, `instead`) and before the mod's `shot_think` handlers (which may still move it): two calls
  (`bh_events.h` `ev_pure_path`, axis 0 then 1), then the position = origin + (mirror·dx, dy) and the velocity
  +0x64/+0x68 = the step from the position before this update (the path's last point) / dt. Not while the shot is
  ending (`hod.shot_end`), its mod is off, or a `hod.spawn_shot` runs on this worker.
- **Failure:** a failed call (trap, gas, depth, NaN) with a number default answers that number for both axes (then
  the function is off: the default every frame until the drain turns the mod off); with `native` there is no answer,
  nothing is written, and the shot goes on by its own update along the last velocity (the path's tangent).

**The hit-flags census (§15.2), a dev-only build:** `tools/hodproxy/tests/harness/build_proxy_hitcensus.cmd` (the dev AOT proxy
plus `-DHOD_HIT_CENSUS=1`) -> `out/proxy_hitcensus/dxgi.dll`. Feature `hitcensus`, implied in that build (always on):
at 823C4EC8 (order 11, inside the request guard) each distinct tuple (query flags +4, entry flags +4, mode r5, the
game's answer, and per side the owner (+20) and source (+16) objects' vtable and +8 word through the handle table) goes
into a 1024-slot lock-free table (no lock, log or allocation inside the collision lock); the player update (order 1)
logs new tuples every 2 s (`hitcensus: q ... e ... mode .. hit ..`). `proxyrelease.py` refuses its marker, so it can't
ship. Queued with runner 22 (boot check, then a run with melee, a sub-weapon, enemy melee and shots on the player, a
shield guard). `hit_filter` stays "not yet" until the census names the kinds.

**Offline results:** test_bh_pure 152/152 on wasm3 (the old 126 plus `test_path`: 13 manifest cases, the option's
fields, two mods' paths, a shot without path_args, a trap with a number default and with native, the drain, a mod off);
`run_aot.sh pure` 155/155 with the pools compiled (4 compiled-tier loads, 0 fallbacks); fields golden 109 (the call
site: origin, mirror, summed age, velocity, no answer); all 22 run_all suites (game 768);
test_behaviourmod 399 (`shot_path_key`); test_wasmcheck 191; test_aotcache 55; the release proxy builds and
`proxyrelease.mod_specific` finds nothing in it (and finds `hitcensus` in the census DLL).
**Owed in game (runner):** the boot check of the next dev proxy, then a declared shot with a `shot_path` (a sine wave)
and one whose function traps.

**Game 7d (runner 26, proxy_8b452a9, 2026-12-03):** the trap mod passes: one trap line, the mod is turned off, and
the shot keeps its own path. The **sine mod crashed the game in 2 of 2 runs.** One crash was a read of guest
0x442A6DBA, which is the float 681.7 used as a pointer; the other was a read of guest 0. Both went through exe+0x10CFACB,
just after the first shot_think. **Cause:** `behaviour_shot_path` read and wrote the position (+0x5C/+0x60) and the
velocity (+0x64/+0x68) on the shot's **wrapper** entity. Those offsets belong to the shot's **module object**, as for
`hod.shot`'s x/y/vx/vy (INVENTORY_FAMILIARS_CATACOMBS.md: shot object +0x5C pos, +0x64 velocity). The wrapper keeps its
own position at +0x2C/+0x30 (HOD_PROXY_FINAL_REVIEWS), and its +0x5C..+0x68 are other fields, which the path overwrote
with floats. **Fixed** (the module object, guarded, no write of a non-finite point). **Owed:** the sine rerun.

## 17. `cell_height`: the design on collision_shapes v2 (2026-12-03, Opus, proxy writer; not built)

K10's proxy side (cdb21ca, `hodkinds 2`) builds any v2 body from a 16-row mask (`collshapes::build_shape`), so the
blocker of §15.3 is gone. Decisions (Opus; the user asleep):

- **Signature: `(i32 x 0-15) -> i32 top 0-16`, baked (16 calls).** The body of column x is rows top..15 (16: an empty
  column). A height function is what the name promises and what authors want (curves, ramps, steps from parameters);
  bodies that hang or float are written as masks. `kPureKinds`/`wasmpure.KINDS` change from `(x 0-14, y 0-15)`.
  The v2 rule decides what passes: tops 0-4 read F, 5-12 read B, 13-15 are refused (seen empty with a body), and the
  quantised profile may change only at column 8 (so x 0-7 must all be F or all B, the same for x 8-15).
- **Where it is declared:** a `collision_shapes` entry with `"height": "<pure id>"` in place of `mask` / `rects` (the
  same mod's `behaviour.pure` entry of kind `cell_height`). `kinds.py` checks the kind and writes the shape line with
  `pure:<pure id>` in the mask field; the start needs a proxy mark for it (a new `hodkinds 3`, refused otherwise).
- **Where it is baked: in the proxy, at load.** `install_hooks` already runs `cs_prepare` (the kind file) before
  `bh::boot` (the mods and their bakes) and `collshapes_boot` after both. `parse_kinds` keeps a `pure:` shape unbuilt;
  after `bh::boot` each one is filled from its mod's baked table (`pure_baked`) into a mask, then `build_shape`; a
  refused body (the v2 rule's `why`), a missing or failed function, or its mod off makes that one shape **act like its
  stock code** (as without the engine), with one log line naming the shape and the reason. Other shapes are untouched.
- **The editor:** it can't run the function, so a pure shape is drawn as a placeholder (its cell hatched, "made by
  <pure id>"); the Mod Loader's check can't apply the v2 rule ahead either (the proxy's log says why at the start).
- **Not chosen:** baking in the Mod Loader (Python has no WebAssembly runtime; `hodwasmprep` would need wasm3 and a
  release rebuild) and baking in the editor's browser (then it is an authoring tool, not an engine kind).

Build list: `bh_wasmpure.h`/`wasmpure.py` signature; `kinds.py` parse/write + mark; `modloader` mark check; editor
placeholder; `collshapes.h` `parse_kinds` deferred shapes + a fill pass; `hodproxy.cpp` the fill between `bh::boot` and
`collshapes_boot`; tests in `test_bh_pure` (bake -> mask), `test_collshapes`, `test_kinds_v2`. Also (doc review): a
`bh` accessor from (mod id, pure id) to the baked table for `hodproxy.cpp`; the kind file's header `kinds 3` when a
start has a pure shape (`parse_kinds` takes 1 or 2 today); `test_behaviourmod`'s "a kind not yet available" case uses
`cell_height` and moves to another kind.

### 17.1 Built (2026-12-03, Opus, proxy writer)

`cell_height` is **live** as designed above. What was built:

- **Kind:** `(i32 x 0-15) -> i32 top 0-16`, baked over 16 inputs (`bh_wasmpure.h` kPureKinds[1], `wasmpure.KINDS`),
  available. `hit_filter` now takes over as the "not yet" example in the tests.
- **Manifest:** a `collision_shapes` entry's `"height": "<pure id>"` (exactly one of `rects`, `mask`, `height`) must
  name one of the block's `pure` entries of kind `cell_height` (`kinds.parse_shape`, `pure_heights`). The parsed
  shape has `mask` None, `pure` its id, `version` 3. `files_text` writes `pure:<id>` in the mask field and `kinds 3`
  at the top when a used shape is such a shape; the Mod Loader refuses such a start without `hodkinds 3`
  (`kinds.PROXY_MARK3`, `hodmods` ready id `kinds3`).
- **Proxy:** `collshapes::parse_kinds` takes `kinds 3`; a `pure:` shape (only in a kinds 3 file) is kept unbuilt and
  recorded in `Set::pure`. `hodproxy.cpp` `install_hooks`, after `bh::boot` and before `collshapes_boot`, runs
  `collshapes::fill_pure` with `bh::pure_cell_tops` (the mod by id, its function by id, the 16 baked tops; nullptr
  or why not). Each column x becomes rows top..15, then `build_shape` (the v1/v2 rules). No answer (mod not loaded or
  off, no such function, wrong kind, failed bake) or a refused body: the shape is zeroed and its stage slots cleared,
  so `shape_at` gives null and the cell reads as its stock code; one `kinds: warning:` line each. A proxy without the
  behaviour engine answers every such shape with "no behaviour engine" (stock). Mark `hodkinds 3` is logged.
- **Editor:** the server's catalogue sends `pure` instead of `mask`; `shapes.js` shows a full-cell placeholder in the
  kind's colour, cross-hatched, named "<name> (made by <id>)".

**Offline results:** test_bh_pure 170/170 (new `test_cell`: the baked tops, a built body byte-identical to the same
mask, refused / missing / wrong-kind / mod-off shapes reading stock, the kind file's rules); `run_aot.sh pure` 173/173
compiled (6 compiled-tier loads, 0 fallbacks); all 22 run_all suites; test_collshapes (proxy) 62; test_kinds_v2 42;
test_kinds 111; test_behaviourmod 399; hodlib test_collshapes 33; browser suites shapes 37, collext 18.
**Owed in game (runner):** boot check of the next dev proxy; a level with a `height` shape (a ramp-like step: F left,
B right) standing and walking on it, and one whose function's body is refused (the cell acts like stock, the log line).

## 18. The hit-flags census: what it found, and `hit_filter`'s final form (2026-12-03, Opus, proxy writer; not built)

**The census (runner 23, 7a/7b PASS):** the dev census proxy (6104b54) on Ch1, Simon (149 distinct tuples) and Alucard
(164), 226 distinct together, 0 not recorded, no crash. Logs: side notes `runner23\c1_simon.proxy.log`,
`c2_alucard.proxy.log`, step times in `census_7b_runner23.md`. Covered: whip / sword melee, a sub-weapon, enemy contact
and an enemy shot on the player, Alucard's Y. Not covered: a shield guard (no block was seen).

**Fact 1: the entity word `+8` names the object class** (the source handle's entity, through the handle table):
1 a stage object (vtable 821E74D0, flags 00030081; seen only touching the player: a hazard or pickup, not a candle), **2 a player** (vtable 821E9230), **4 an
enemy** (one vtable per enemy kind: 821E2658, 821E2D68, 821E3B00, ...), **8 a player's sub-weapon** (Simon's
821EE1E0 flags 80000802; Alucard's 821F02C0 flags 80001002, not rechecked) (**corrected in §18.2**: first named a
weapon swing), **0x10 an enemy shot** (821EA310, 821EA258, 821EA438, 821EC8E0; owner an enemy), **0x20 a player's
main weapon hit** (821E9B78, flags 800200C1 / 80020021; owner a player; Simon's whip: **corrected in §18.2**, first
named a player shot or sub-weapon). Records with no source handle (+16 = 0) also take part (queries 00000008 / 00000002: stage hurt boxes and
hazards; what weapons strike there, 00000008, is likely the candles: a guess).

**Fact 2: the flags byte is not a kind.** Bits 30-31 are the side (0x80000000 player, 0x40000000 enemy), bits 0-4 the
role (0x1 body/contact, 0x2 attack, 0x8 can be hit, 0x10 guard: an enemy's 40000011), bits 24-26 a category ignore
mask (the player's hurt box is 80000008, 81000008, 82000008 or 87000008 over time: invulnerability), bits 11-17 vary
by weapon / character (0x800 Simon's sub-weapon, 0x1000 Alucard's 821F02C0, 0x20000 the main-weapon hit and shots;
relabelled after §18.2). §15.2's sketch `((flags >> 24) & 0xC0) | (flags &
0x1F)` would give a whip and a sub-weapon the same kind: dropped.

**Fact 3: the query is not always the attacker.** 823C4EC8 runs both ways, and the mode r5 says which: observed
modes with the game's "hit":

| mode | query | entry | who attacks |
| --- | --- | --- | --- |
| 0x01 | enemy body / hurt box (4000000x, 40000011), or a no-handle 00000008 | player weapon, player shot, the player (Alucard's Y) | entry |
| 0x0C | player weapon / shot | enemy body / hurt box, an enemy shot (a sub-weapon cancelling it) | query |
| 0x15, 0x40000015 | the player's hurt box (80/81/82/87000008) | enemy body, enemy shot, stage object | entry |
| 0x03 | enemy shot | the player's hurt box, the player's weapon | query |
| 0x40000001 | no-handle hurt box (00000008: a candle) | player weapon / shot | entry |
| 0x40000002 | no-handle attack (00000002: a hazard) | the player's hurt box | query |
| 0x40000008 | the player (80000000, no role bits) | enemy body | none: body push, never filtered |

**Decision (Opus): `hit_filter (i32 attacker, i32 target, i32 how) -> i32 0/1`, baked over 8 x 8 x 4 (256 inputs).**
- attacker / target: the class of each side's **source** object (+16 through the handle table, its `+8`): 0 none
  (no handle: stage hurt boxes and hazards), 1 stage object, 2 player, 3 enemy, 4 player sub-weapon, 5 enemy shot,
  6 player main weapon (whip), 7 anything else (meanings of 4 and 6 corrected in §18.2).
- which side attacks: by the mode, from the table above (entry attacks in 0x01, 0x15, 0x40000015, 0x40000001; query
  attacks in 0x0C, 0x03, 0x40000002). Any other mode (0x40000008 and modes not seen) is never filtered.
- how: 0 the attacker's record has the attack bit 0x2, 1 it has 0x1 without 0x2 (enemy bodies, but also the main-weapon
  hits 800200C1 (the whip, §18.2) / 80020021 / 80020041 and the enemy shot 40020901: the role bit, not "is a shot"; the guide must
  say so), 2-3 reserved (baked, never asked). Two pairs have no hittable bit on either side (mode 0x03 enemy shot
  40020102 vs the whip, mode 0x0C a player shot vs an enemy shot): "query attacks" there is the table's reading.
- `kPureKinds[3]`: np 3, nd 3, dlo {0, 0, 0}, dhi {7, 7, 3}, range 0..1, available (wasmpure.KINDS the same).
- The call site as §15.2: a hook after the game's 823C4EC8 (order > 11, inside the request guard): when the game
  answers hit, the mode is in the table and some on mod's baked answer for (attacker, target, how) is 0, answer 0. It
  only removes hits. A table read per call (no WebAssembly, no lock); a counter like `g_pure_curve` lets the hook
  return at once with no hit_filter. The handle-table reads are the census build's (`[0x8291D9F0] + 0xAC`, 16-byte
  entries), bounds-checked.
- Owed with it: tests in test_bh_pure (bake, the mode table, class mapping from fake records), fields golden if the
  hook reads guest fields through features.h, the changelog, start-here; in game: a mod that makes the player immune
  to enemy shots (attacker 5, target 2 -> 0) and one that stops sub-weapons hurting enemies (4, 3 -> 0; §18.2); a shield
  guard still owed to the census.

### 18.1 Built (2026-12-03, Opus, proxy writer)

`hit_filter` is **live** as decided above; all five kinds are available now.

- **Kind:** `bh_wasmpure.h` kPureKinds[3] and `wasmpure.KINDS["hit_filter"]`: `(i32, i32, i32) -> i32`, clamped
  0..1, baked over 8 x 8 x 4 (dlo {0, 0, 0}, dhi {7, 7, 3}), available. Counted in `g_pure_hit` (bh_pure.h, like
  `g_pure_curve`: only once its table is baked; `pure_close` takes it back).
- **The rules** (`bh_events.h`, plain functions the offline test runs): `hit_attacker_side(mode)` (1 entry in 0x01,
  0x15, 0x40000015, 0x40000001; 0 query in 0x0C, 0x03, 0x40000002; -1 otherwise), `hit_class(has handle, found, +8)`
  (exact words 1/2/4/8/0x10/0x20 -> 1-6; no handle 0; a handle the table doesn't hold, or another word, 7),
  `hit_how(flags)` (0x2 -> 0, else 1), `ev_pure_hit_keep(a, t, how)` (false when any on mod's baked answer is below
  0.5; outside the domain no answer).
- **The hook:** `features.h` `behaviour_hit_filter`, 823C4EC8 order 12 (inside the request guard, order 10, whose
  `when` is now strikes **or** a hit_filter; the census, order 11, sees the filtered answer). It saves r3-r5, calls the
  game, and only when the game said hit, `g_pure_hit` > 0 and the mode names a side, probes both records (24 bytes),
  reads each source handle +16 through `hubcore::entity_of` (the object probed 12 bytes) and the attacker's flags +4,
  then sets r3 = 0 if `ev_pure_hit_keep` says so. Booted only when a hit_filter loaded (`behaviour_hit_when`).
- No fields golden: the guest reads are those six words; the logic is in bh_events.h.

**Offline results:** test_bh_pure 183/183 (new `test_hit`: the mode table, the classes, how, two mods with three
filters, a clamped answer, outside the domain, a mod off, the count; `test_bake` 256 inputs; the "not yet" cases now
use an unknown kind); test_behaviourmod 398; test_wasmcheck 191; the proxy compiles with and without the census.
**Owed in game (runner):** boot check of the next dev proxy; a mod with `noshot` (5, 2 -> 0): enemy shots pass
through the player, enemy contact still hurts; a mod with `nosub` (4, 3 -> 0 since §18.2; first built as 6, 3):
sub-weapons pass through enemies, the whip still hits; the shield guard's tuple (census) still owed.

### 18.2 Game check H2 and the census H2c: classes 4 and 6 were named the wrong way round (2026-12-03)

H2 (runner 24, proxy_8b452a9) with `nosub` as first built, (6, 3) -> 0: Simon's **sub-weapon (B) hit still landed**
and his **whip (X) hit was gone**. The census build of the same commit (proxy_hitcensus_8b452a9; its census at order
11 sees the filtered answer) with B x3 / 5 s / X x3, with and without the mod (runner24 `h2c_ctrl`, `h2c_nosub`):

- the **whip** hit's source is vtable 821E9B78, **+8 0x20**, flags 800200C1 (owner the player): its tuples read
  `hit 0` with the mod (modes 0C and 01, both directions) and its HURT (22.8, elements 192) is gone;
- the **thrown sub-weapon**'s source is vtable 821EE1E0, **+8 0x08**, flags 80000802: `hit 1` in both runs (HURT 10,
  elements 2048).

So §18's Fact 1 named them backwards (now marked there; Alucard's 821F02C0, +8 0x08, flags 80001002, was not
rechecked: by its class it would be his sub-weapon, not his sword). The hook, the mode table and the +8 -> class numbers stay; only the meanings change: **4 = a player's
sub-weapon (+8 0x08), 6 = a player's main weapon hit (+8 0x20: Simon's whip; other weapons not checked)**. `how` follows: the sub-weapon record
has the attack bit (0), the whip's does not (1). Changed: the kind's site text (bh_wasmpure.h, wasmpure.py), the
`hit_class` comment, the test mod `nosub` and puremod's `nosub` (now 4 on 3), the reference, the changelog.
Other characters' main weapons and sub-weapons (and player spells / souls) are not checked yet: they may use other
classes.

**Game results (runner 25, proxy_8b452a9, 2026-12-03):**
- **H2 PASS** with the new `nosub` (4, 3): in two runs the sub-weapon was thrown (MP 100 -> 57 over three throws) and never hurt the
  penned zombie, and the whip landed twice in each; the control had 3 sub-weapon hits and 2 whip hits. (One earlier
  run had no whip hit; it did not reproduce in 2 census runs or these 2 runs: a missed swing.)
- **Census X-only / B-only (no mod):** the classes are disjoint per weapon: an X-only run has only 821E9B78 (+8 0x20)
  tuples, a B-only run only 821EE1E0 (+8 0x08). With the mod, the census shows the sub-weapon's tuples at `hit 0`
  and the whip's at `hit 1`.
- **H1** (`noshot`): the whip and enemy contact still hurt (PASS); an enemy shot reaching the player was never seen,
  even without the mod: **still owed** (a stage where an enemy shot hits the player).
- **C1** (`cell_height`, zz_test_cellheight): PASS: `hodkinds 3`, one warning (toolow); step's walls and landing match
  step-mask; toolow reads as a full 16-px block (raw code 0x13); no crash.

## 19. Which of the user's own mods gain from WASM: none converted (2026-12-03, Opus)

The user asked to convert any of their own mods to WASM where the compiled tier's speed helps. In scope: the
Mod Loader's built-in mods (`tools/modloader/mods/*.hodmod`, sources in `tools/modloader/builtin/`) and the example
mods (`examples/`). Out of scope: Dana's five CVHDmods ports, Nathan, `tools/dana_mods/`. The measured gains of the
compiled tier (section 11, in game 2026-12-01): math 8.5x, arrays 15.6x, division about 10x, mixed 1.43x, loops that
mostly call the host 0.88x (slower).

| Script | Runs | Spends its time on | Decision |
| --- | --- | --- | --- |
| `hitbox-overlay` `hitbox_overlay.lua` (358 lines) | once a frame, only while shown | up to 500 quads of vertex math in Lua tables, `hod.collision_boxes` / `hod.cell_runs` / `hod.cell_mask` results, ~130 per-letter `hod.draw` calls, one `hod.draw_quads` of ~2000 vertex tables | **Kept in Lua.** Measured offline (`tools/hodproxy/tests/harness/bench_overlay`, the host calls stubbed): about 0.2 ms a frame of its own Lua-side work on a busy screen (100 boxes, 400 runs; 1.2 % of a 60 fps frame; up to about 0.3 ms with shape cells, which the bench leaves out), only while the debug overlay is on; the real host cost of its draws was not measured and gets no speedup compiled (0.88x). A port would save an estimated 100-170 us of a debug tool. Its debug-view calls have been WASM imports since e0e3618 (Lua/WASM parity, the user's "All calls should be available in both lua and wasm"), so a port is possible now, but still not worth it; if a profile in game ever shows the overlay costing frames, the cheaper fix is a flat vertex buffer for `hod.draw_quads` and one text call. |
| `music-zones` `music_zones.lua` | each local player's update | a point-in-rectangle scan over the stage's few zones, `hod.music` on a change | Kept: trivial work, host calls. |
| `jump-boots`, `speed-boots` (shipped inside `collision-shapes`) | item events; a per-player `frame` handler while boosted | `hod.modifier` / `hod.withdraw`, one `hod.body_override` a frame | Kept: per-event, host calls. |
| `inventory-example` `inventory_item.lua` | item events | `hod.modifier` | Kept: per-event. |
| `charlotte-jump-kick`, `charlotte-triple-jump`, `yoko-dive-kick`, `sound-heap`, `survival-arena`, `time-limit` | (no script) | manifest data only | Nothing to convert. |
| `examples/silly_soma_item` | each player's update | 15 `hod.get` equip reads, modifiers on a change | Kept: almost all host calls (0.88x on AOT). |
| `examples/lua/thrown_subweapon` | each player's update, up to 4 actors | a few adds per actor, `hod.strike` / `hod.draw` / `hod.sound` per actor | Kept: host calls dominate. |
| `examples/script_features/*` (6 small demos) | events | one or two host calls | Kept: they demonstrate the Lua API. |
| `examples/wasm/bench`, `examples/wasm/refectio` | | | Already WASM. |

So no user mod has hot, compute-heavy code that the compiled tier would speed up by a useful amount: the one
per-frame script with real computation is a debug tool that costs about 0.2 ms of Lua work while shown. Nothing was
converted; no file of a mod changed. (The user then asked for every call in both languages: the Lua/WASM parity work,
BEHAVIOUR_API_SPEC.md "Debug view" and "Lua/WASM parity" sections.)
