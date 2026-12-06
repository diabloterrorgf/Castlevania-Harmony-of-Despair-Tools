@echo off
rem Stage P: the pure-function test (test_bh_pure.cpp, wasm3 build) and its modules out\puremod.wasm, out\purebad.wasm
rem (a 4 KB shadow stack: the pure window). build_aot.cmd pure builds the AOT variant; run_aot.sh pure runs both.
setlocal
set ROOT=%~dp0..\..\..\..\
call "%ROOT%tools\vsenv.cmd" >nul 2>nul || exit /b 1
if not exist "%~dp0out" mkdir "%~dp0out"
set LLVM=%ROOT%toolchain\clang+llvm-20.1.8-x86_64-pc-windows-msvc\bin
set /p W3FLAGS=<"%ROOT%tools\hodproxy\behaviour\vendor\flags.txt"
for %%m in (puremod purebad) do (
  "%LLVM%\clang.exe" --target=wasm32 -mcpu=mvp -O2 -nostdlib -Wl,--no-entry -Wl,--allow-undefined ^
    -Wl,-z,stack-size=4096 -Wl,--initial-memory=131072 -Wl,--max-memory=131072 "%~dp0wasm_test\%%m.c" ^
    -o "%~dp0out\%%m.wasm" || exit /b 1
)
"%LLVM%\clang++.exe" -O1 -std=c++20 -fuse-ld=lld -Wall -Wno-unused-function %W3FLAGS% -D_CRT_SECURE_NO_WARNINGS ^
  "%~dp0test_bh_pure.cpp" "%~dp0out\lua\*.o" "%~dp0out\wasm3\*.o" -o "%~dp0out\test_bh_pure.exe" -lkernel32 || exit /b 1
del "%~dp0out\*.lib" "%~dp0out\*.exp" 2>nul
endlocal
