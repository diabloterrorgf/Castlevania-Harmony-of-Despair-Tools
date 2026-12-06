@echo off
rem Builds the patched Lua (tools\hodproxy\behaviour\lua, as C) and the Lua front end's tests
rem (tools\hodproxy\tests\harness\out\test_bh_lua.exe)
setlocal
set ROOT=%~dp0..\..\..\..\
call "%ROOT%tools\vsenv.cmd" || exit /b 1
set LLVM=%ROOT%toolchain\clang+llvm-20.1.8-x86_64-pc-windows-msvc\bin
set LUA=%ROOT%tools\hodproxy\behaviour\lua
if not exist "%~dp0out\lua" mkdir "%~dp0out\lua"
for %%f in ("%LUA%\*.c") do (
  "%LLVM%\clang.exe" -c -O2 -std=c99 -Wall -Wno-unused-function -D_CRT_SECURE_NO_WARNINGS "%%f" -o "%~dp0out\lua\%%~nf.o" || exit /b 1
)
"%LLVM%\clang++.exe" -O1 -std=c++20 -fuse-ld=lld -Wall -Wno-unused-function -D_CRT_SECURE_NO_WARNINGS ^
  "%~dp0test_bh_lua.cpp" "%~dp0out\lua\*.o" -o "%~dp0out\test_bh_lua.exe" -lkernel32 || exit /b 1
del "%~dp0out\*.lib" "%~dp0out\*.exp" 2>nul
endlocal
