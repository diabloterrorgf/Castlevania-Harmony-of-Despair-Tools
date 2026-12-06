@echo off
rem Builds the patched wasm3 (tools\hodproxy\behaviour\wasm3, as C), the test module (out\testmod.wasm, clang's wasm32
rem target, MVP) and the WebAssembly front end's tests (out\test_bh_wasm.exe)
setlocal
set ROOT=%~dp0..\..\..\..\
call "%ROOT%tools\vsenv.cmd" || exit /b 1
set LLVM=%ROOT%toolchain\clang+llvm-20.1.8-x86_64-pc-windows-msvc\bin
set W3=%ROOT%tools\hodproxy\behaviour\wasm3
set /p W3FLAGS=<"%ROOT%tools\hodproxy\behaviour\vendor\flags.txt"
if not exist "%~dp0out\wasm3" mkdir "%~dp0out\wasm3"
for %%f in ("%W3%\*.c") do (
  "%LLVM%\clang.exe" -c -O2 -std=c99 -Wno-unused-function %W3FLAGS% -D_CRT_SECURE_NO_WARNINGS "%%f" -o "%~dp0out\wasm3\%%~nf.o" || exit /b 1
)
"%LLVM%\clang.exe" --target=wasm32 -mcpu=mvp -O2 -nostdlib -Wl,--no-entry -Wl,--allow-undefined ^
  -Wl,--initial-memory=131072 -Wl,--max-memory=16777216 "%~dp0wasm_test\testmod.c" -o "%~dp0out\testmod.wasm" || exit /b 1
"%LLVM%\clang++.exe" -O1 -std=c++20 -fuse-ld=lld -Wall -Wno-unused-function %W3FLAGS% -D_CRT_SECURE_NO_WARNINGS ^
  "%~dp0test_bh_wasm.cpp" "%~dp0out\wasm3\*.o" -o "%~dp0out\test_bh_wasm.exe" -lkernel32 || exit /b 1
del "%~dp0out\*.lib" "%~dp0out\*.exp" 2>nul
endlocal
