@echo off
rem Builds the DLC variant sprite names test (dlcspr.h; hodproxy.cpp's hooks checked by
rem source). Run the test from tools\hodproxy\tests\harness (it reads ..\..\hodproxy.cpp).
setlocal
set ROOT=%~dp0..\..\..\..\
call "%ROOT%tools\vsenv.cmd" || exit /b 1
if not exist "%~dp0out" mkdir "%~dp0out"
set LLVM=%ROOT%toolchain\clang+llvm-20.1.8-x86_64-pc-windows-msvc\bin
"%LLVM%\clang++.exe" -O1 -std=c++20 -fuse-ld=lld -Wall -D_CRT_SECURE_NO_WARNINGS ^
  "%~dp0test_dlcspr.cpp" -o "%~dp0out\test_dlcspr.exe" || exit /b 1
del "%~dp0out\test_dlcspr.lib" "%~dp0out\test_dlcspr.exp" 2>nul
endlocal
