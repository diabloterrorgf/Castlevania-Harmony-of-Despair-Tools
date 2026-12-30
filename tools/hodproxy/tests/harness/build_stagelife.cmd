@echo off
rem Mods over stages: the online role at a stage's start, event bursts, hod.vars, touch boxes, strikes over a pause,
rem the memory cap, mistyped options (tools\hodproxy\tests\harness\out\test_bh_stagelife.exe). After build_lua, build_wasm.
setlocal
set ROOT=%~dp0..\..\..\..\
call "%ROOT%tools\vsenv.cmd" || exit /b 1
if not exist "%~dp0out" mkdir "%~dp0out"
set LLVM=%ROOT%toolchain\clang+llvm-20.1.8-x86_64-pc-windows-msvc\bin
set /p W3FLAGS=<"%ROOT%tools\hodproxy\behaviour\vendor\flags.txt"
py -3 -I "%~dp0extract_features.py" "%~dp0stagelife_names.txt" "%~dp0out\stagelife_extract.inc" || exit /b 1
"%LLVM%\clang++.exe" -O1 -std=c++20 -fuse-ld=lld -Wall -Wno-unused-function %W3FLAGS% -D_CRT_SECURE_NO_WARNINGS -I"%ROOT%tools\hodproxy" ^
  "%~dp0test_bh_stagelife.cpp" "%~dp0out\lua\*.o" "%~dp0out\wasm3\*.o" -o "%~dp0out\test_bh_stagelife.exe" -lkernel32 || exit /b 1
del "%~dp0out\*.lib" "%~dp0out\*.exp" 2>nul
endlocal
