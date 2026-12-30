@echo off
rem The sound banks and cues of script mods with Japanese voices: features.h's own code (extract_features.py, the names
rem in golden\soundlang_names.txt) on a fake game. build_soundlang.cmd builds out\test_bh_soundlang.exe.
setlocal
set ROOT=%~dp0..\..\..\..\
call "%ROOT%tools\vsenv.cmd" >nul 2>nul || exit /b 1
if not defined HOD_TOOLCHAIN set "HOD_TOOLCHAIN=%ROOT%toolchain"
if not exist "%~dp0out" mkdir "%~dp0out"
if not defined NAMES set "NAMES=%~dp0golden\soundlang_names.txt"
py -3 -I "%~dp0extract_features.py" "%NAMES%" "%~dp0out\soundlang_extract.inc" || exit /b 1
"%HOD_TOOLCHAIN%\clang+llvm-20.1.8-x86_64-pc-windows-msvc\bin\clang++.exe" -O1 -std=c++20 -fuse-ld=lld -Wall -Wno-unused-function -Wno-unused-variable ^
  -Wno-unused-const-variable -D_CRT_SECURE_NO_WARNINGS -DUNICODE -D_UNICODE -I"%ROOT%tools\hodproxy" "%~dp0test_bh_soundlang.cpp" ^
  -o "%~dp0out\test_bh_soundlang.exe" -lkernel32 || exit /b 1
del "%~dp0out\*.lib" "%~dp0out\*.exp" 2>nul
endlocal
