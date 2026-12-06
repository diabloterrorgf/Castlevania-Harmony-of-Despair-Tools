# Hitbox overlay: per-frame Lua cost (offline)

Times the built-in hitbox overlay's `after_update` handler (`tools/modloader/builtin/hitbox-overlay/hitbox_overlay.lua`)
on the proxy's own Lua 5.4 objects (`tools/hodproxy/tests/harness/out/lua/*.o`, from `build_lua.cmd`), with a mock `hod` table
for a busy screen: NB boxes (rects, quads, circles), NR cell runs (plain and slopes; no shape cells, which add about 50 us), the legend.

    set R=<checkout>
    "%R%\toolchain\clang+llvm-20.1.8-x86_64-pc-windows-msvc\bin\clang.exe" -O2 -include stdlib.h ^
      -I"%R%\tools\hodproxy\behaviour\lua" host.c "%R%\tools\hodproxy\tests\harness\out\lua\*.o" -o host.exe
    set OVL=%R%\tools\modloader\builtin\hitbox-overlay\hitbox_overlay.lua
    host.exe bench.lua          (NB / NR environment variables: 100 / 400 by default)
    host.exe mockcost.lua       (the mock's own data building, to subtract)

Result 2026-12-03 (this PC): 30/150 159 us, 100/400 279 us, 200/800 367 us a frame; the mock's data alone 81 us at
100/400. So the overlay's own work is about 200 us a frame on a busy screen, only while it is shown
(WASM_LOADTIME_COMPILE.md section 19).
