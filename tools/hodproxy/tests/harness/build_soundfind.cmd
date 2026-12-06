@echo off
rem bh_soundfind.h's offline test (test_bh_soundfind.cpp). build_soundfind.cmd [hodproxy folder, default tools\hodproxy]
setlocal
set ROOT=%~dp0..\..\..\..\
call "%ROOT%tools\vsenv.cmd" >nul 2>nul || exit /b 1
if not exist "%~dp0out" mkdir "%~dp0out"
set LLVM=%ROOT%toolchain\clang+llvm-20.1.8-x86_64-pc-windows-msvc\bin
set H=%~1
if "%H%"=="" set H=%ROOT%tools\hodproxy
"%LLVM%\clang++.exe" -O1 -std=c++20 -fuse-ld=lld -Wall -Wno-unused-function -D_CRT_SECURE_NO_WARNINGS -DUNICODE -D_UNICODE ^
  -I"%H%" "%~dp0test_bh_soundfind.cpp" -o "%~dp0out\test_bh_soundfind.exe" -lkernel32 || exit /b 1
del "%~dp0out\*.lib" "%~dp0out\*.exp" 2>nul
endlocal
