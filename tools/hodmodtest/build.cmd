@echo off
rem Builds tools\bin\hodmodtest\hodmod_test.exe (the offline runner of `hodtools test`: runner.cpp) against the behaviour
rem engine's headers and its own patched Lua and wasm3 (tools\hodproxy\behaviour, read only), with the portable LLVM in
rem toolchain\ and the MSVC libraries (tools\vsenv.cmd). The C runtime is linked in (no DLLs next to it) and source
rem paths are trimmed. Takes a minute. tools\build_exe.py runs it; hodlib\modtest.py runs the exe (and this, in a
rem checkout, when the exe is missing or older than the engine).
rem   build.cmd [output folder] [OpenHoD tree]
rem With an OpenHoD tree (a fork checkout, e.g. recomps\hodfork\HarmonyRecomp-sdk) it builds hodmod_test2.exe instead:
rem behaviour API 2, the engine as OpenHoD builds it (-DHOD_FORK_HOST, from the tree's copy of it in
rem src\hod\behaviour\proxy\hodproxy\behaviour with its bh_values.h, and src\hod\items\items.cpp), and runner.cpp's
rem stand-ins for what OpenHoD's bh_host.cpp adds.
setlocal
set ROOT=%~dp0..\..\
for %%i in ("%ROOT%") do set ROOT=%%~fi
set BH=%ROOT%tools\hodproxy\behaviour
set LLVM=%ROOT%toolchain\clang+llvm-20.1.8-x86_64-pc-windows-msvc\bin
set D=%~1
if "%D%"=="" set D=%ROOT%tools\bin\hodmodtest
call "%~dp0..\ownbin.cmd" "%D%" || exit /b 1
set FORK=%~2
set EXE=hodmod_test
set EXTRA=
if not "%FORK%"=="" (
  for %%i in ("%FORK%") do set FORK=%%~fi
  set EXE=hodmod_test2
)
rem (a folder of its own: two trees may build at the same time)
set O=%TEMP%\%EXE%_build_%RANDOM%%RANDOM%
if not "%FORK%"=="" set BH=%FORK%\src\hod\behaviour\proxy\hodproxy\behaviour
if not "%FORK%"=="" set EXTRA=-DHOD_FORK_HOST=1 -DHOD_WASM_AOT=0 "%FORK%\src\hod\items\items.cpp"
if not exist "%BH%\bh_engine.h" (echo hodmodtest build: no behaviour engine at "%BH%" & exit /b 1)
if not exist "%LLVM%\clang.exe" (echo hodmodtest build: no LLVM at "%LLVM%" & exit /b 1)
call "%ROOT%tools\vsenv.cmd" >nul 2>nul || exit /b 1
set /p W3FLAGS=<"%BH%\vendor\flags.txt"
if exist "%O%" rmdir /s /q "%O%"
mkdir "%O%\lua" || exit /b 1
mkdir "%O%\wasm3" || exit /b 1
if not exist "%D%" mkdir "%D%" || exit /b 1
set FLAGS=-O2 -w -D_CRT_SECURE_NO_WARNINGS -fms-runtime-lib=static "-ffile-prefix-map=%ROOT%=."
for %%f in ("%BH%\lua\*.c") do (
  "%LLVM%\clang.exe" -c %FLAGS% -std=c99 "%%f" -o "%O%\lua\%%~nf.o" || exit /b 1
)
for %%f in ("%BH%\wasm3\*.c") do (
  "%LLVM%\clang.exe" -c %FLAGS% -std=c99 %W3FLAGS% "%%f" -o "%O%\wasm3\%%~nf.o" || exit /b 1
)
"%LLVM%\clang++.exe" %FLAGS% -O1 -std=c++20 -fuse-ld=lld %W3FLAGS% "-I%BH%" %EXTRA% "%~dp0runner.cpp" "%O%\lua\*.o" ^
  "%O%\wasm3\*.o" -o "%D%\%EXE%.exe" -lkernel32 || exit /b 1
del "%D%\%EXE%.lib" "%D%\%EXE%.exp" "%D%\%EXE%.pdb" 2>nul
rmdir /s /q "%O%"
endlocal & exit /b 0
