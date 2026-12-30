@echo off
rem Builds the collision query test (bh_hitlocks.h, hubcore.h collision_locked, behaviour_query extracted from
rem features.h, the engine with Lua). Run the test from tools\hodproxy\tests\harness. Needs build_lua.cmd and build_wasm.cmd first.
setlocal
set ROOT=%~dp0..\..\..\..\
call "%ROOT%tools\vsenv.cmd" || exit /b 1
if not exist "%~dp0out" mkdir "%~dp0out"
py -3 -I "%~dp0extract_features.py" "%~dp0query_names.txt" "%~dp0out\query_extract.inc" || exit /b 1
set /p W3FLAGS=<"%ROOT%tools\hodproxy\behaviour\vendor\flags.txt"
set LLVM=%ROOT%toolchain\clang+llvm-20.1.8-x86_64-pc-windows-msvc\bin
"%LLVM%\clang++.exe" -O1 -std=c++20 -fuse-ld=lld -Wall -Wno-unused-function -Wno-unused-variable %W3FLAGS% -D_CRT_SECURE_NO_WARNINGS ^
  "%~dp0test_bh_query.cpp" "%~dp0out\lua\*.o" "%~dp0out\wasm3\*.o" -o "%~dp0out\test_bh_query.exe" -lkernel32 || exit /b 1
del "%~dp0out\*.lib" "%~dp0out\*.exp" 2>nul
endlocal
