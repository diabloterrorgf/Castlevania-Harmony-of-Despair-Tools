@echo off
rem Builds the base-copy settings test (bcxkeep.h: which copies keep their baseclones.txt settings; hodproxy.cpp's
rem sound-only copy path checked by source). Run the test from tools\hodproxy\tests\harness (it reads ..\..\hodproxy.cpp).
setlocal
set ROOT=%~dp0..\..\..\..\
call "%ROOT%tools\vsenv.cmd" || exit /b 1
if not exist "%~dp0out" mkdir "%~dp0out"
set LLVM=%ROOT%toolchain\clang+llvm-20.1.8-x86_64-pc-windows-msvc\bin
"%LLVM%\clang++.exe" -O1 -std=c++20 -fuse-ld=lld -Wall -D_CRT_SECURE_NO_WARNINGS ^
  "%~dp0test_bcxkeep.cpp" -o "%~dp0out\test_bcxkeep.exe" || exit /b 1
del "%~dp0out\test_bcxkeep.lib" "%~dp0out\test_bcxkeep.exp" 2>nul
endlocal
