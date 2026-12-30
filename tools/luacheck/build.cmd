@echo off
rem Builds tools\bin\luacheck\hodluac.exe (the behaviour scripts' syntax check: hodluac.c) from the behaviour engine's
rem own patched Lua 5.4.9 in tools\hodproxy\behaviour\lua (read only), with the portable LLVM in toolchain\ and the MSVC
rem libraries (tools\vsenv.cmd). The C runtime is linked in (no DLLs next to it) and source paths are trimmed. Takes
rem a few seconds. tools\build_exe.py runs it; hodlib\luacheck.py runs the exe.
rem   build.cmd [output folder]
setlocal
set ROOT=%~dp0..\..\
for %%i in ("%ROOT%") do set ROOT=%%~fi
set LUA=%ROOT%tools\hodproxy\behaviour\lua
set LLVM=%ROOT%toolchain\clang+llvm-20.1.8-x86_64-pc-windows-msvc\bin
set D=%~1
if "%D%"=="" set D=%ROOT%tools\bin\luacheck
call "%~dp0..\ownbin.cmd" "%D%" || exit /b 1
if not exist "%LLVM%\clang.exe" (echo luacheck build: no LLVM at "%LLVM%" & exit /b 1)
call "%ROOT%tools\vsenv.cmd" >nul || exit /b 1
set O=%TEMP%\hodluac_build_%RANDOM%%RANDOM%
if exist "%O%" rmdir /s /q "%O%"
mkdir "%O%" || exit /b 1
if not exist "%D%" mkdir "%D%" || exit /b 1
set FLAGS=-O2 -std=c99 -w -D_CRT_SECURE_NO_WARNINGS -fms-runtime-lib=static "-ffile-prefix-map=%ROOT%=."
for %%f in ("%LUA%\*.c") do (
  "%LLVM%\clang.exe" -c %FLAGS% "%%f" -o "%O%\%%~nf.o" || exit /b 1
)
"%LLVM%\clang.exe" %FLAGS% -fuse-ld=lld -I"%LUA%" "%~dp0hodluac.c" "%O%\*.o" -o "%D%\hodluac.exe" || exit /b 1
del "%D%\hodluac.lib" "%D%\hodluac.exp" "%D%\hodluac.pdb" 2>nul
rmdir /s /q "%O%"
endlocal & exit /b 0
