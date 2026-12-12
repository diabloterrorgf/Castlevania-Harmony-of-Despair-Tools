@echo off
rem Builds the fitted-sprite tests (bh_screenfit.h: out\test_bh_screenfit.exe). Run the test from
rem tools\hodproxy\tests\harness.
setlocal
set ROOT=%~dp0..\..\..\..\
call "%ROOT%tools\vsenv.cmd" || exit /b 1
if not exist "%~dp0out" mkdir "%~dp0out"
set LLVM=%ROOT%toolchain\clang+llvm-20.1.8-x86_64-pc-windows-msvc\bin
"%LLVM%\clang++.exe" -O1 -std=c++20 -fuse-ld=lld -Wall -Wno-unused-function -D_CRT_SECURE_NO_WARNINGS ^
  "%~dp0test_bh_screenfit.cpp" -o "%~dp0out\test_bh_screenfit.exe" -lkernel32 || exit /b 1
del "%~dp0out\test_bh_screenfit.lib" "%~dp0out\test_bh_screenfit.exp" 2>nul
endlocal
