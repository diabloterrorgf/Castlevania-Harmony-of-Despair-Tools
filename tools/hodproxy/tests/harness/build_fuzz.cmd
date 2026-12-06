@echo off
rem Builds the ASan fuzz of the WASM pre-validator (tools\hodproxy\tests\harness\out\fuzz_precheck.exe)
setlocal
set ROOT=%~dp0..\..\..\..\
call "%ROOT%tools\vsenv.cmd" || exit /b 1
if not exist "%~dp0out" mkdir "%~dp0out"
set LLVM=%ROOT%toolchain\clang+llvm-20.1.8-x86_64-pc-windows-msvc\bin
"%LLVM%\clang++.exe" -O1 -g -std=c++20 -fsanitize=address -fuse-ld=lld -D_CRT_SECURE_NO_WARNINGS ^
  "%~dp0fuzz_precheck.cpp" -o "%~dp0out\fuzz_precheck.exe" || exit /b 1
copy /y "%ROOT%toolchain\clang+llvm-20.1.8-x86_64-pc-windows-msvc\lib\clang\20\lib\windows\clang_rt.asan_dynamic-x86_64.dll" "%~dp0out\" >nul
endlocal
