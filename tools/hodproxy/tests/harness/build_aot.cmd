@echo off
rem C2 (dev AOT tier): builds a suite's AOT variant out\test_bh_<suite>_aot.exe: the same test source with
rem -DHOD_WASM_AOT=1, linked with WAMR's AOT runtime (tools\hodproxy\behaviour\wamr\build_wamr.cmd, out\wamr_objs).
rem Run build_<suite>.cmd first (its modules and Lua/wasm3 objects). Also builds out\hodwasmprep.exe.
rem   build_aot.cmd <suite> [nowamr]
setlocal
set ROOT=%~dp0..\..\..\..\
set S=%~1
set SRC=test_bh_%S%.cpp
if not "%~3"=="" set SRC=%~3
if "%S%"=="" (echo usage: build_aot.cmd suite & exit /b 2)
call "%ROOT%tools\vsenv.cmd" >nul 2>nul
if not exist "%~dp0out" mkdir "%~dp0out"
set LLVM=%ROOT%toolchain\clang+llvm-20.1.8-x86_64-pc-windows-msvc\bin
set /p W3FLAGS=<"%ROOT%tools\hodproxy\behaviour\vendor\flags.txt"
set WI=%ROOT%tools\hodproxy\behaviour\wamr\src\core\iwasm\include
if not "%~2"=="nowamr" (call "%ROOT%tools\hodproxy\behaviour\wamr\build_wamr.cmd" || exit /b 1)
"%LLVM%\clang++.exe" -O1 -std=c++20 -fuse-ld=lld -Wall -Wno-unused-function %W3FLAGS% -D_CRT_SECURE_NO_WARNINGS ^
  -DHOD_WASM_AOT=1 -I"%WI%" "%~dp0%SRC%" "%~dp0out\lua\*.o" "%~dp0out\wasm3\*.o" "%~dp0out\wamr_objs\*.o" ^
  "%~dp0out\wamr_objs\*.obj" -o "%~dp0out\test_bh_%S%_aot.exe" -lkernel32 || exit /b 1
"%LLVM%\clang++.exe" -O1 -std=c++20 -fuse-ld=lld -D_CRT_SECURE_NO_WARNINGS ^
  "%ROOT%tools\hodproxy\behaviour\wamr\hodwasmprep.cpp" -o "%~dp0out\hodwasmprep.exe" || exit /b 1
del "%~dp0out\*.lib" "%~dp0out\*.exp" 2>nul
endlocal
