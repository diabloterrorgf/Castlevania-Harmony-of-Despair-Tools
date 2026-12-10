@echo off
rem Builds the Menace copies' online player-rects test (lastrects.h; hodproxy.cpp's and features.h's use of it checked by source).
rem Run the test from tools\hodproxy\tests\harness (it reads ..\..\hodproxy.cpp and ..\..\features.h).
setlocal
set ROOT=%~dp0..\..\..\..\
call "%ROOT%tools\vsenv.cmd" || exit /b 1
if not exist "%~dp0out" mkdir "%~dp0out"
set LLVM=%ROOT%toolchain\clang+llvm-20.1.8-x86_64-pc-windows-msvc\bin
"%LLVM%\clang++.exe" -O1 -std=c++20 -fuse-ld=lld -Wall -Wno-unused-function -Wno-unused-variable -D_CRT_SECURE_NO_WARNINGS ^
  "%~dp0test_lastrects.cpp" -o "%~dp0out\test_lastrects.exe" -lkernel32 || exit /b 1
del "%~dp0out\*.lib" "%~dp0out\*.exp" 2>nul
endlocal
