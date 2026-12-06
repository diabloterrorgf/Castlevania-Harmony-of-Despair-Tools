@echo off
rem WASM_LOADTIME_COMPILE.md C2: compiles WAMR 2.4.6's AOT runtime (AOT only: no interpreter, JIT, libc, WASI,
rem threads, shared memory, SIMD or ref-types; software memory and native-stack bounds checks) for the proxy's dev AOT
rem tier, plus the proxy's own WAMR platform layer (hod_wamr_platform.c: W2 + W3) instead of WAMR's Windows platform
rem files (TLS, sockets, files). The dev builds call it and, from 2026-12-01, the release tools\hodproxy\build.cmd.
rem   build_wamr.cmd <WAMR source root> <output folder>
rem Defaults: src (WAMR 2.4.6's AOT runtime files, unchanged, vendored by vendor_wamr.py) and
rem tools\hodproxy\tests\harness\out\wamr_objs. __FILE__ maps to "wamr" (WAMR's asserts and logs name their files: a shipped
rem dxgi.dll never carries this PC's folders, leakcheck.py).
setlocal
set ROOT=%~dp0..\..\..\..\
set W=%~1
if "%W%"=="" set W=%~dp0src
set O=%~2
if "%O%"=="" set O=%ROOT%tools\hodproxy\tests\harness\out\wamr_objs
if not exist "%W%\core\iwasm\aot\aot_runtime.c" (echo build_wamr: no WAMR source at %W% & exit /b 1)
call "%ROOT%tools\vsenv.cmd" >nul 2>nul
where ml64 >nul 2>nul || (echo build_wamr: no ml64 ^(VS build tools^) & exit /b 1)
set LLVM=%ROOT%toolchain\clang+llvm-20.1.8-x86_64-pc-windows-msvc\bin
set C=%W%\core
set DEFS=-DBH_FREE=wasm_runtime_free -DBH_MALLOC=wasm_runtime_malloc -DBH_PLATFORM_WINDOWS -DBUILD_TARGET_X86_64 ^
 -DCOMPILING_WASM_RUNTIME_API=1 -DHAVE_STRUCT_TIMESPEC -DWASM_DISABLE_HW_BOUND_CHECK=1 -DWASM_DISABLE_STACK_HW_BOUND_CHECK=1 ^
 -DWASM_DISABLE_WAKEUP_BLOCKING_OP=0 -DWASM_ENABLE_AOT=1 -DWASM_ENABLE_INTERP=0 -DWASM_ENABLE_FAST_INTERP=0 -DWASM_ENABLE_JIT=0 ^
 -DWASM_ENABLE_FAST_JIT=0 -DWASM_ENABLE_AOT_INTRINSICS=1 -DWASM_ENABLE_BULK_MEMORY=1 -DWASM_ENABLE_EXTENDED_CONST_EXPR=0 ^
 -DWASM_ENABLE_MINI_LOADER=0 -DWASM_ENABLE_MULTI_MODULE=0 -DWASM_ENABLE_QUICK_AOT_ENTRY=1 -DWASM_ENABLE_SHARED_MEMORY=0 ^
 -DWASM_ENABLE_SHRUNK_MEMORY=1 -DWASM_ENABLE_LIBC_BUILTIN=0 -DWASM_ENABLE_LIBC_WASI=0 -DWASM_ENABLE_THREAD_MGR=0 ^
 -DWASM_ENABLE_LIB_PTHREAD=0 -DWASM_ENABLE_SIMD=0 -DWASM_ENABLE_REF_TYPES=0 -DWASM_ENABLE_GC=0 ^
 -DWASM_GLOBAL_HEAP_SIZE=10485760 -D_WINSOCK_DEPRECATED_NO_WARNINGS -D_CRT_SECURE_NO_WARNINGS ^
 -DWASM_RUNTIME_API_EXTERN= -DWASM_API_EXTERN= -U_MSC_BUILD
rem (WASM_RUNTIME_API_EXTERN empty and _MSC_BUILD undefined: clang predefines _MSC_BUILD, under which WAMR's headers
rem  declare its API and BH_MALLOC/BH_FREE __declspec(dllexport), and dxgi.dll must export nothing new)
set INCS=-I"%C%\iwasm\aot" -I"%C%\iwasm\include" -I"%C%\shared\platform\windows" -I"%C%\shared\platform\include" ^
 -I"%C%\shared\mem-alloc" -I"%C%\iwasm\common" -I"%C%\shared\utils"
if exist "%O%" rmdir /s /q "%O%"
mkdir "%O%" || exit /b 1
for %%f in (
  "%C%\iwasm\common\wasm_application.c" "%C%\iwasm\common\wasm_blocking_op.c" "%C%\iwasm\common\wasm_exec_env.c"
  "%C%\iwasm\common\wasm_loader_common.c" "%C%\iwasm\common\wasm_memory.c" "%C%\iwasm\common\wasm_native.c"
  "%C%\iwasm\common\wasm_runtime_common.c"
  "%C%\iwasm\aot\aot_intrinsic.c" "%C%\iwasm\aot\aot_loader.c" "%C%\iwasm\aot\aot_runtime.c"
  "%C%\iwasm\aot\arch\aot_reloc_x86_64.c"
  "%C%\shared\mem-alloc\mem_alloc.c" "%C%\shared\mem-alloc\ems\ems_alloc.c" "%C%\shared\mem-alloc\ems\ems_gc.c"
  "%C%\shared\mem-alloc\ems\ems_hmu.c" "%C%\shared\mem-alloc\ems\ems_kfc.c"
  "%C%\shared\utils\bh_assert.c" "%C%\shared\utils\bh_bitmap.c" "%C%\shared\utils\bh_common.c" "%C%\shared\utils\bh_hashmap.c"
  "%C%\shared\utils\bh_leb128.c" "%C%\shared\utils\bh_list.c" "%C%\shared\utils\bh_log.c"
  "%C%\shared\utils\bh_vector.c" "%C%\shared\platform\common\memory\mremap.c"
  "%~dp0hod_wamr_platform.c" "%~dp0hod_wamr_glue.c"
) do (
  "%LLVM%\clang.exe" -c -O2 -std=gnu99 -ffunction-sections -fdata-sections -w "-fmacro-prefix-map=%W%=wamr" "-fmacro-prefix-map=%~dp0=wamr/" %DEFS% %INCS% "%%~f" -o "%O%\%%~nf.o" || exit /b 1
)
set /p W3FLAGS=<"%~dp0..\vendor\flags.txt"
"%LLVM%\clang.exe" -c -O2 -std=c99 -w %W3FLAGS% -D_CRT_SECURE_NO_WARNINGS -I"%~dp0..\wasm3" "%~dp0hod_m3_glue.c" -o "%O%\hod_m3_glue.o" || exit /b 1
ml64 /nologo /c /Fo"%O%\invokeNative_em64.obj" "%C%\iwasm\common\arch\invokeNative_em64.asm" >nul || exit /b 1
endlocal & exit /b 0
