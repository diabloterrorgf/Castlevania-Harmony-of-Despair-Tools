@echo off
rem Builds the event tests (out\evmod.wasm + out\test_bh_events.exe) against the Lua and wasm3 objects of
rem build_lua.cmd and build_wasm.cmd (run those first). Run the test from tools\hodproxy\tests\harness.
setlocal
set ROOT=%~dp0..\..\..\..\
call "%ROOT%tools\vsenv.cmd" || exit /b 1
if not exist "%~dp0out" mkdir "%~dp0out"
set LLVM=%ROOT%toolchain\clang+llvm-20.1.8-x86_64-pc-windows-msvc\bin
set /p W3FLAGS=<"%ROOT%tools\hodproxy\behaviour\vendor\flags.txt"
"%LLVM%\clang.exe" --target=wasm32 -mcpu=mvp -O2 -nostdlib -Wl,--no-entry -Wl,--allow-undefined ^
  -Wl,--initial-memory=131072 -Wl,--max-memory=16777216 "%~dp0wasm_test\evmod.c" -o "%~dp0out\evmod.wasm" || exit /b 1
"%LLVM%\clang.exe" --target=wasm32 -mcpu=mvp -O2 -nostdlib -Wl,--no-entry -Wl,--allow-undefined ^
  -Wl,--initial-memory=131072 -Wl,--max-memory=16777216 "%~dp0wasm_test\objmod.c" -o "%~dp0out\objmod.wasm" || exit /b 1
"%LLVM%\clang.exe" --target=wasm32 -mcpu=mvp -O2 -nostdlib -Wl,--no-entry -Wl,--allow-undefined ^
  -Wl,--initial-memory=131072 -Wl,--max-memory=16777216 "%~dp0wasm_test\ansmod.c" -o "%~dp0out\ansmod.wasm" || exit /b 1
"%LLVM%\clang.exe" --target=wasm32 -mcpu=mvp -O2 -nostdlib -Wl,--no-entry -Wl,--allow-undefined ^
  -Wl,--initial-memory=131072 -Wl,--max-memory=16777216 "%~dp0wasm_test\recmod.c" -o "%~dp0out\recmod.wasm" || exit /b 1
"%LLVM%\clang.exe" --target=wasm32 -mcpu=mvp -O2 -nostdlib -Wl,--no-entry -Wl,--allow-undefined ^
  -Wl,--initial-memory=131072 -Wl,--max-memory=16777216 "%~dp0wasm_test\dbgmod.c" -o "%~dp0out\dbgmod.wasm" || exit /b 1
"%LLVM%\clang++.exe" -O1 -std=c++20 -fuse-ld=lld -Wall -Wno-unused-function %W3FLAGS% -D_CRT_SECURE_NO_WARNINGS ^
  "%~dp0test_bh_events.cpp" "%~dp0out\lua\*.o" "%~dp0out\wasm3\*.o" -o "%~dp0out\test_bh_events.exe" -lkernel32 || exit /b 1
del "%~dp0out\*.lib" "%~dp0out\*.exp" 2>nul
endlocal
