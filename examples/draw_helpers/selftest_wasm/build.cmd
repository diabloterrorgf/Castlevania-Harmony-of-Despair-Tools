@echo off
rem Builds main.wasm (the C drawing helpers' offline tests) from main.c and ..\hoddraw.h with clang's wasm32 target.
rem clang: set CLANG to its full path, or have clang on PATH (LLVM or wasi-sdk), or use the checkout's toolchain folder.
rem Run the tests: py -3 tools\hodtools.py test examples\draw_helpers\selftest_wasm
setlocal
set HERE=%~dp0
set ROOT=%HERE%..\..\..\
if not defined CLANG set CLANG=clang
where "%CLANG%" >nul 2>nul || set CLANG=%ROOT%toolchain\clang+llvm-20.1.8-x86_64-pc-windows-msvc\bin\clang.exe
"%CLANG%" --target=wasm32 -mcpu=mvp -O2 -nostdlib -fno-builtin -Wl,--no-entry -Wl,--allow-undefined ^
  -Wl,--initial-memory=1048576 -Wl,--max-memory=16777216 "%HERE%main.c" -o "%HERE%main.wasm" || exit /b 1
endlocal
