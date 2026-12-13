# DLC module reuse: one official enemy module, many drives (design, 2026-12-13)

Fixes B-em-dlc-stock-beside-variant (cause: `work/gtc12/dlcspr_review.md`). **Built 2026-12-13** (proxy side,
T-proxy-dlc-module-reuse; §6 says what differs from this plan); game check owed C-proxy-dlc-module-reuse. Tags: [code] seen in code,
[log] seen in a log, [inf] inferred.

## 1. Facts checked

- `0x826565F0(r3 path, r4 min_version)` calls `XexLoadImage(r3 path, r4 9, r5 min_version, r6 &out)` (the import
  thunk 0x82872C7C) and returns the handle, or 0 after 0x82658520 on failure. `0x826565A8(r3 path)` is the same with
  min_version 0. These two are the only callers of the XexLoadImage thunk, so every guest module load passes through
  one of them [code: tools/ppc.py dis/callers]. `0x82656530(r3 handle)` is the only caller of the XexUnloadImage thunk
  0x82872C5C [code; thunks named in generated/default/harmonyrecomp_init.cpp].
- The enemy path is a std::string built by the spawn `sub_8224C478` (also `sub_8224CA78`, `sub_825960B8`):
  `<drive>` + `":\dll\enemy\"` + name + `".dll"` (strings 0x821E17DC / 0x821E17EC). It lives on the caller's stack or
  heap, so it is writable, and it is destroyed after the constructor returns (0x8224C614) [code for 8224C478; inf for
  the other two].
- The drive is `sprintf("%s%02d", "DLC", n)` (0x8259A62C, strings 0x821F3E48 / 0x821F3E58). So it is always
  `DLCnn`, five characters for packages 1-99, and `"DLC11:"` and `"DLC17:"` have the same length [code]. A plain
  variant's name is a case flip of its base (`variant_name`), so the whole path keeps its length [code].
- The stand-in constructor `0x82250B78` gets the drive entry from the +92 lookup (`sub_8259B9C0`) as r5, separately
  from the path (r4). It stores the drive in +0xF3B4 (then appends ":") before it loads the module. It keeps the
  handle in +0xF3D0, and the object from export 1 in +0xF3D8. So the sprite and sound mount never comes from the load
  path [code]. Its destructor `0x82251008` unloads +0xF3D0 through 0x82656530: one reference per stand-in [code].
- `XModule::Matches` (xmodule.cpp:41) compares the name it is given case-insensitively with three things: the
  module's bare file name, its name, and its full path. `GetModule` passes the resolved absolute path
  (`\Device\Content\NN\...`), so only the full-path test can match, and different drives never match. The same path
  in a different case does match (two variants of one base from one package) [code].
- `LoadUserModule` runs `LoadFromFile` before its `module_libraries_` duplicate check (kernel_state.cpp:664-688). The
  key there is `NormalizeGuestPath`: drive dropped, lower-cased. `UnloadUserModule` erases that key, so a module that
  was fully unloaded loads cleanly again [code]. The crash itself: [log] `logs_harmonyrecomp_001.log` l.751-758.
- **Reuse is safe.**
  - The two images are byte-identical: `customenemies._finalize` copies `dll/enemy/<base>.dll`. On Wrexxial the code
    comes from the host library keyed by the lower-cased guest path, whatever the bytes are [code].
  - Each stand-in calls export 1, which allocates its own object through the exe allocator it passes in. The
    module's .data holds only shared globals (allocate/free 0x885313E4/E8, set again on every factory call), and the
    record comes through the stand-in (+0xC0) [code + review §3].
  - A variant on a shared module is the same as a second stock skeleton in the stage, which the game always handles.
    Dojutsu reused the module and the variant worked (ENEMY_DLLS §5.2) [doc]. Hardware matched by name [inf].

## 2. Hook point and rule

- Hook both load wrappers, 0x826565F0 and 0x826565A8, on r3 (the path), plus the unload wrapper 0x82656530 (r3, the
  handle). This is one hub feature, `dlc-module-reuse`, order 5 (outermost, before `wmap::module_load` at 50). It is
  on without HOD_FEATURES, like collision-guard, because it is a crash fix and nothing mod-specific.
- **What counts as the same module:**
  - The path matches `^DLC\d\d:\\dll\\enemy\\([A-Za-z0-9_]{1,24})\.dll$` exactly.
  - The lower-cased file name has a host library next to the exe (`harmonyrecomp_<name>.dll`, case-insensitive;
    one GetFileAttributes per new name, cached).
  - Only the 42 official enemy modules can pass. Player, shot, skill and `game:` paths are never touched. Clones
    (no host library, their own image base) are never touched, and base-game clones load no DLL.
- **The table:** a fixed array of 64 slots {lower name, path[64], handle, refs, inflight} under one SRWLOCK. There
  is no thread_local; each call keeps its own state on the host stack.
- **On load:**
  1. Lock the table.
  2. If a slot for the name exists, remember the original bytes and copy the slot's path over r3. The lengths are
     equal; if they are not, nothing is rewritten and the case is logged. Then `inflight++`.
  3. If no slot exists, claim one with this path and `inflight = 1` before the load. This closes the race where
     two threads load two drives at once.
  4. Unlock and call next.
  5. Put the original bytes back, so nothing after the call sees the rewrite.
  6. Lock: `inflight--`. If a handle came back, `refs++` and set or check the handle. A reused load must return
     the slot's handle; anything else is logged once.
  7. If `refs == 0 && inflight == 0`, free the slot.
- **On unload:** if r3 is a slot's handle, call next, then `refs--`. When the count reaches 0 with nothing
  inflight, free the slot.
- So a slot lives exactly while the module is loaded through it. It is not reset per stage and needs no stage hook.
  A path from a stage that has ended, or a file that has since been reinstalled, is never used: once the last stand-in
  goes, the next load uses its own drive as on a fresh run.
- **Failure modes:**
  - The first load fails (missing file or a bad image): the slot is freed. A load waiting on it was rewritten to the
    same failing path and returns 0 too. That stand-in skips its factory (`beq 0x82250fd4`), so the enemy is
    missing but nothing crashes, the same as today's refused variant. The next spawn starts fresh.
  - A rewritten load that loses the runtime's "already being loaded by another thread" race returns 0 the same way.
    That is the runtime's own behaviour for two stock spawns on one path. There is never a retry with the original
    path, because that is exactly the overwrite this fix prevents.
  - An unreadable r3, no terminator within 64 bytes, or a full table: pass through and log once.
  - Loads made before the hooks were installed are not counted. Boot installs the hooks before any stage [inf].
- **Interaction with other hooks:**
  - The dlcspr hooks (0x822510C8, 0x8225BF80) key on the record name and the +0xF3B4 mount, never the module path,
    so they are unchanged.
  - `wmap::module_load` runs inside next and sees the rewritten path. Its `late_for` key is the lower-cased file
    name, which is the same.
  - Clones at their own bases are filtered out by the host-library test.
  - charhost's own loads through 0x826565F0 are player paths and are filtered out.

## 3. Boot code check, tests, kit

- **Code check:** the hub's per-row FNV over the host function.
  - For 0x826565F0 and 0x826565A8, reuse the existing rows' size and hash (features.h:6798-6799).
  - For 0x82656530, add a new row; its size and hash come from harmonyrecomp.map and `gen_hubmasks.py`.
  - All three rows are one part. If any is refused, all three pass through and the proxy logs
    `dlc modules: reuse off (code check)`. The guard in §4 then still applies.
- **Unit tests** (`tests/harness/test_dlcreuse.cpp`, pure logic in `dlcreuse.h`):
  - The filter accepts and refuses the right paths: `game:\dll\player`, `DLC5:`, `DLC100:`, a path without
    `.dll`, a name over 24 characters, a missing host library.
  - Stock first, then the variant: the variant's path is rewritten, then restored, with the same length.
  - The variant first, then the stock load: the stock load is rewritten to DLC17.
  - Two variants of one base from one package.
  - The first load fails: the slot is freed, and the next load is a fresh one.
  - Concurrency: a load claims a slot that is still inflight.
  - Unload: after the last unload the slot is gone; a stray handle is ignored.
  - A full table.
  - Plus a Python check like `test_modsites.py`: the three rows are present with order 5 and the
    `dlc-module-reuse` part.
- **Game-sense kit** `dlcreuse.json`, folded into an autoplay run (`hs play`), with a custom two-pen level, Origins
  needed and a proxy with this feature:
  - L1: a stock R. Skeleton plus a red plain variant (`DLL_fCskl`), stock placed first.
  - L2: the same with the variant placed first.
  - After 0.5 min of play, expect:
    - the game is alive;
    - `read enemies` shows both skeletons alive with stand-in +0xF3D8 not 0, and the same +0xF3D0 handle;
    - the game log has no `refusing duplicate load`, and exactly one `dll_fcskl` module load per stage entry;
    - the proxy log shows `dlc modules: DLL_fCskl reuses DLC11:\dll\enemy\DLL_FCskl.dll`.
  - Then a play that kills every skeleton, expecting no crash: this checks unload, reload and the slot freeing.
  - Fold the old D1 colour look into it: the variant stays red beside the stock skeleton.
  - The kit's level needs the guard lifted for this proxy (§4).

## 4. The tools' guard once this lands

- `_stock_beside_variant` stops refusing when the target is Wrexxial with a HoD proxy that has `dlc-module-reuse`.
  The tools know this from the proxy they install: `enemyproxy` places `tools/bin/hodproxy/dxgi.dll`, and its
  version or feature marker is checked.
- It keeps refusing for a target without such a proxy. At most it warns there: "the stock enemy and the copy share
  one module and one look per stage" (the bare-name sprite cache; dlcspr fixes only the main set).
- Close B-em-dlc-stock-beside-variant once the kit passes. The case the guard never covered, official names a stock
  enemy spawns itself (Fleaman's DLL_FCaltair / DLL_FCfranc), is then covered by the proxy too.

## 5. Risks

- [inf] Hardware semantics are not seen: if XexLoadImage on hardware did not reuse across drives, the game was never
  tested that way. The Dojutsu evidence and the byte-identical image make reuse the safe choice whichever way.
- [inf] The ref count assumes that only the two wrappers load and only 0x82656530 unloads after boot [code for the
  thunk callers]. A runtime-internal `XexLoadImage` from the host would bypass it. None was found.
- The rewrite only works while every official enemy module path has the same length on both drives (DLCnn). A
  future drive format with another length disables the rewrite for that name (it is logged), and the guard has to
  stay.

## 6. As built (2026-12-13)

- `tools/hodproxy/dlcreuse.h`: the filter, the table and `around_load` (rewrite, call, restore). features.h `dlcmod`:
  the handlers; hodproxy.cpp `hub_implied` always adds `dlc-module-reuse`. Harness: `tests/harness/test_dlcreuse.cpp`
  (`build_dlcreuse.cmd`), with a fake runtime and a 4-thread race.
- Code check: the hub refuses a row only when the hook can't be placed (the host FNV is only counted). So `dlcmod`
  checks the three wrappers' guest code itself at its first call, against `hubmasks.h` (regenerated with
  0x82656530: guest 0x38 bytes). A difference turns the whole feature to pass-through and logs `dlc modules: reuse
  off (code check ...)`; otherwise `dlc modules: reuse on (...)`.
- Log lines: `dlc modules: <name> reuses <slot path>` (the first 32 rewrites), and `dlc modules: <lower name>: the
  last reference is gone, its slot freed` only for a slot that was reused (a one-drive module stays quiet).
- Unload: the reference drops whatever 0x82656530 returns (one reference per stand-in). When it reaches 0 with a
  load in flight, the slot's handle is cleared, so that load's own handle becomes the slot's.
- The tools' guard (§4): `customenemies.proxy_reuses_dlc_modules()` reads `tools/bin/hodproxy/dxgi.dll` (in a kit,
  the kit's proxy) for `HOD_FEATURES` and `dlc-module-reuse\0`. It does not know the target.
- Kit: `work/dlcreuse_1213/` (`make_dlcreuse_kit.py`): R1 stock first, R2 variant first; a no-fight play, then the
  stage times up (R. Skeletons rebuild themselves, so kills never unload). Folds the dlcspr D1 colour look.
