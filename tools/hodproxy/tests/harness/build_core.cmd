@echo off
rem Builds the behaviour engine core tests (tools\hodproxy\tests\harness\out\test_bh_core.exe)
setlocal
set ROOT=%~dp0..\..\..\..\
call "%ROOT%tools\vsenv.cmd" || exit /b 1
set CL="%ROOT%toolchain\clang+llvm-20.1.8-x86_64-pc-windows-msvc\bin\clang++.exe"
if not exist "%~dp0out" mkdir "%~dp0out"
%CL% -O2 -std=c++20 -fuse-ld=lld -Wall -Wno-unused-function -D_CRT_SECURE_NO_WARNINGS ^
  "%~dp0test_bh_core.cpp" -o "%~dp0out\test_bh_core.exe" -lkernel32 || exit /b 1
del "%~dp0out\*.lib" "%~dp0out\*.exp" 2>nul
endlocal
