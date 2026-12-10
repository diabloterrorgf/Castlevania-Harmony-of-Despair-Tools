@echo off
rem Builds the bounded-waits stress test (srwwait.h, and the voice-language and Martial Arts sites extracted from
rem features.h). Run the test from tools\hodproxy\tests\harness (it reads features.h and roster.h for its source check).
setlocal
set ROOT=%~dp0..\..\..\..\
call "%ROOT%tools\vsenv.cmd" || exit /b 1
if not exist "%~dp0out" mkdir "%~dp0out"
py -3 -I "%~dp0extract_features.py" "%~dp0waits_names.txt" "%~dp0out\waits_extract.inc" || exit /b 1
set LLVM=%ROOT%toolchain\clang+llvm-20.1.8-x86_64-pc-windows-msvc\bin
"%LLVM%\clang++.exe" -O1 -std=c++20 -fuse-ld=lld -Wall -Wno-unused-function -Wno-unused-variable -D_CRT_SECURE_NO_WARNINGS ^
  "%~dp0test_bh_waits.cpp" -o "%~dp0out\test_bh_waits.exe" -lkernel32 || exit /b 1
del "%~dp0out\*.lib" "%~dp0out\*.exp" 2>nul
endlocal
