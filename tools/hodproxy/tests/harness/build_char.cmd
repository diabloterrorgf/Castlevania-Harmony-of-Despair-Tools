@echo off
rem Builds the host character tests (out\charmod.wasm and its refused variants, out\test_bh_char.exe) against the Lua
rem and wasm3 objects of build_lua.cmd and build_wasm.cmd (run those first). Run the test from tools\hodproxy\tests\harness.
setlocal
set ROOT=%~dp0..\..\..\..\
call "%ROOT%tools\vsenv.cmd" || exit /b 1
if not exist "%~dp0out" mkdir "%~dp0out"
if not defined LLVM set LLVM=%ROOT%toolchain\clang+llvm-20.1.8-x86_64-pc-windows-msvc\bin
set /p W3FLAGS=<"%ROOT%tools\hodproxy\behaviour\vendor\flags.txt"
"%LLVM%\clang.exe" --target=wasm32 -mcpu=mvp -O2 -nostdlib -Wl,--no-entry -Wl,--allow-undefined -DVARIANT=0 ^
  -Wl,--initial-memory=131072 -Wl,--max-memory=16777216 "%~dp0wasm_test\charmod.c" -o "%~dp0out\charmod.wasm" || exit /b 1
"%LLVM%\clang.exe" --target=wasm32 -mcpu=mvp -O2 -nostdlib -Wl,--no-entry -Wl,--allow-undefined -DVARIANT=1 ^
  -Wl,--initial-memory=131072 -Wl,--max-memory=16777216 "%~dp0wasm_test\charmod.c" -o "%~dp0out\charbad1.wasm" || exit /b 1
"%LLVM%\clang.exe" --target=wasm32 -mcpu=mvp -O2 -nostdlib -Wl,--no-entry -Wl,--allow-undefined -DVARIANT=2 ^
  -Wl,--initial-memory=131072 -Wl,--max-memory=16777216 "%~dp0wasm_test\charmod.c" -o "%~dp0out\charbad2.wasm" || exit /b 1
"%LLVM%\clang.exe" --target=wasm32 -mcpu=mvp -O2 -nostdlib -Wl,--no-entry -Wl,--allow-undefined -DVARIANT=3 ^
  -Wl,--initial-memory=131072 -Wl,--max-memory=16777216 "%~dp0wasm_test\charmod.c" -o "%~dp0out\charbad3.wasm" || exit /b 1
"%LLVM%\clang.exe" --target=wasm32 -mcpu=mvp -O2 -nostdlib -Wl,--no-entry -Wl,--allow-undefined ^
  -Wl,--initial-memory=131072 -Wl,--max-memory=16777216 "%~dp0wasm_test\menupal.c" -o "%~dp0out\menupal.wasm" || exit /b 1
"%LLVM%\clang++.exe" -O1 -std=c++20 -fuse-ld=lld -Wall -Wno-unused-function %W3FLAGS% -D_CRT_SECURE_NO_WARNINGS ^
  "%~dp0test_bh_char.cpp" "%~dp0out\lua\*.o" "%~dp0out\wasm3\*.o" -o "%~dp0out\test_bh_char.exe" -lkernel32 || exit /b 1
del "%~dp0out\*.lib" "%~dp0out\*.exp" 2>nul
endlocal
