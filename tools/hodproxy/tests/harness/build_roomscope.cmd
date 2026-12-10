@echo off
rem Builds the boss copies' room-word scope test (roomscope.h: group lock, write stack, stage reset; hodproxy.cpp's
rem tables checked by source). Run the test from tools\hodproxy\tests\harness (it reads ..\..\hodproxy.cpp).
setlocal
set ROOT=%~dp0..\..\..\..\
call "%ROOT%tools\vsenv.cmd" || exit /b 1
if not exist "%~dp0out" mkdir "%~dp0out"
set LLVM=%ROOT%toolchain\clang+llvm-20.1.8-x86_64-pc-windows-msvc\bin
"%LLVM%\clang++.exe" -O1 -std=c++20 -fuse-ld=lld -Wall -Wno-unused-function -Wno-unused-variable -D_CRT_SECURE_NO_WARNINGS ^
  "%~dp0test_roomscope.cpp" -o "%~dp0out\test_roomscope.exe" -lkernel32 || exit /b 1
del "%~dp0out\*.lib" "%~dp0out\*.exp" 2>nul
endlocal
