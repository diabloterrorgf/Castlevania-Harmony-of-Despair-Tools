@echo off
rem Builds the feature hub's guest-code check test (out\test_bh_hubguest.exe: hub.h guest_check against hubmasks.h and
rem work\re\default_image.bin). Run the test from tools\hodproxy\tests\harness.
setlocal
set ROOT=%~dp0..\..\..\..\
call "%ROOT%tools\vsenv.cmd" || exit /b 1
if not exist "%~dp0out" mkdir "%~dp0out"
set LLVM=%ROOT%toolchain\clang+llvm-20.1.8-x86_64-pc-windows-msvc\bin
"%LLVM%\clang++.exe" -O1 -std=c++20 -fuse-ld=lld -Wall -Wno-unused-function -D_CRT_SECURE_NO_WARNINGS ^
  "%~dp0test_bh_hubguest.cpp" -o "%~dp0out\test_bh_hubguest.exe" -lkernel32 || exit /b 1
del "%~dp0out\*.lib" "%~dp0out\*.exp" 2>nul
endlocal
