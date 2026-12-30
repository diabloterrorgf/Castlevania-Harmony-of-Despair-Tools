@echo off
rem Builds the sprite-load test (out\test_bh_art.exe: bh_art.h's art_keep and art_registry, OBJECT_HEAP.md section 12).
rem Run it from tools\hodproxy\tests\harness.
setlocal
set ROOT=%~dp0..\..\..\..\
call "%ROOT%tools\vsenv.cmd" || exit /b 1
if not exist "%~dp0out" mkdir "%~dp0out"
if not defined HOD_TOOLCHAIN set "HOD_TOOLCHAIN=%ROOT%toolchain"
set LLVM=%HOD_TOOLCHAIN%\clang+llvm-20.1.8-x86_64-pc-windows-msvc\bin
"%LLVM%\clang++.exe" -O1 -std=c++20 -fuse-ld=lld -Wall -Wno-unused-function -D_CRT_SECURE_NO_WARNINGS ^
  "%~dp0test_bh_art.cpp" -o "%~dp0out\test_bh_art.exe" -lkernel32 || exit /b 1
rem (its OpenHoD form: out\test_bh_art_fork.exe)
"%LLVM%\clang++.exe" -O1 -std=c++20 -fuse-ld=lld -Wall -Wno-unused-function -D_CRT_SECURE_NO_WARNINGS -DHOD_FORK_HOST=1 -DHOD_CTX_F0=0x160 -DNOMINMAX ^
  "%~dp0test_bh_art.cpp" -o "%~dp0out\test_bh_art_fork.exe" -lkernel32 || exit /b 1
del "%~dp0out\*.lib" "%~dp0out\*.exp" 2>nul
endlocal
