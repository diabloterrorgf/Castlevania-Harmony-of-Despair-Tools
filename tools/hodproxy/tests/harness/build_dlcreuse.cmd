@echo off
rem Builds the DLC module reuse test (dlcreuse.h; features.h's rows and hodproxy.cpp's implied feature checked by
rem source). Run the test from tools\hodproxy\tests\harness (it reads ..\..\features.h and others).
setlocal
set ROOT=%~dp0..\..\..\..\
call "%ROOT%tools\vsenv.cmd" || exit /b 1
if not exist "%~dp0out" mkdir "%~dp0out"
set LLVM=%ROOT%toolchain\clang+llvm-20.1.8-x86_64-pc-windows-msvc\bin
"%LLVM%\clang++.exe" -O1 -std=c++20 -fuse-ld=lld -Wall -D_CRT_SECURE_NO_WARNINGS ^
  "%~dp0test_dlcreuse.cpp" -o "%~dp0out\test_dlcreuse.exe" || exit /b 1
del "%~dp0out\test_dlcreuse.lib" "%~dp0out\test_dlcreuse.exp" 2>nul
endlocal
