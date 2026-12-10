@echo off
rem Builds the Dracula copies' 3rd-form walk test (dra3walk.h; hodproxy.cpp's use of it checked by source).
rem Run the test from tools\hodproxy\tests\harness (it reads ..\..\hodproxy.cpp).
setlocal
set ROOT=%~dp0..\..\..\..\
call "%ROOT%tools\vsenv.cmd" || exit /b 1
if not exist "%~dp0out" mkdir "%~dp0out"
set LLVM=%ROOT%toolchain\clang+llvm-20.1.8-x86_64-pc-windows-msvc\bin
"%LLVM%\clang++.exe" -O1 -std=c++20 -fuse-ld=lld -Wall -Wno-unused-function -Wno-unused-variable -D_CRT_SECURE_NO_WARNINGS ^
  "%~dp0test_dra3walk.cpp" -o "%~dp0out\test_dra3walk.exe" -lkernel32 || exit /b 1
del "%~dp0out\*.lib" "%~dp0out\*.exp" 2>nul
endlocal
