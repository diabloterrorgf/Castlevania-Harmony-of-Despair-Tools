@echo off
rem Builds tools\bin\enemyrun\hodenemy_run.exe (runner.cpp: an enemy's script outside the game, for the Enemy Maker's preview
rem and for the converter's proof) with the behaviour engine of this tree and the portable LLVM in toolchain\. The C runtime
rem is linked in and source paths are trimmed. hodlib\enemyrun.py runs it (and this, in a checkout, when the exe is missing
rem or older than the engine).
rem   build.cmd OPENHOD_TREE [output folder]
rem OPENHOD_TREE: an OpenHoD checkout, for its headers beside the engine (src\hod\behaviour\bh_*.h) and src\hod\items.
rem HOD_OLD_AI=0: without the old AI engine (tape.h).
rem HOD_TOOLCHAIN: the folder with clang+llvm-20.1.8 (this tree's toolchain\ when not set).
setlocal
for %%i in ("%~dp0..\..") do set "ROOT=%%~fi\"
if "%~1"=="" (echo usage: build.cmd OPENHOD_TREE [output folder] & exit /b 2)
set "FORK=%~f1"
set "D=%~2"
if "%D%"=="" set "D=%ROOT%tools\bin\enemyrun"
call "%~dp0..\ownbin.cmd" "%D%" || exit /b 1
if not defined HOD_OLD_AI set "HOD_OLD_AI=1"
if not defined HOD_TOOLCHAIN set "HOD_TOOLCHAIN=%ROOT%toolchain"
set "LLVM=%HOD_TOOLCHAIN%\clang+llvm-20.1.8-x86_64-pc-windows-msvc\bin"
set "BH=%ROOT%tools\hodproxy\behaviour"
set "O=%TEMP%\hod_enemyrun_build_%RANDOM%%RANDOM%"
if not exist "%FORK%\src\hod\behaviour\bh_itemext.h" (echo enemyrun build: not an OpenHoD checkout: "%FORK%" & exit /b 1)
if not exist "%LLVM%\clang.exe" (echo enemyrun build: no LLVM at "%LLVM%" & exit /b 1)
call "%ROOT%tools\vsenv.cmd" >nul 2>nul || exit /b 1
set /p W3FLAGS=<"%BH%\vendor\flags.txt"
mkdir "%O%\lua" || exit /b 1
mkdir "%O%\wasm3" || exit /b 1
if not exist "%D%" mkdir "%D%" || exit /b 1
set FLAGS=-O2 -w -D_CRT_SECURE_NO_WARNINGS -fms-runtime-lib=static "-ffile-prefix-map=%ROOT%=." "-ffile-prefix-map=%FORK%=."
for %%f in ("%BH%\lua\*.c") do "%LLVM%\clang.exe" -c %FLAGS% -std=c99 "%%f" -o "%O%\lua\%%~nf.o" || goto failed
for %%f in ("%BH%\wasm3\*.c") do "%LLVM%\clang.exe" -c %FLAGS% -std=c99 %W3FLAGS% "%%f" -o "%O%\wasm3\%%~nf.o" || goto failed
"%LLVM%\clang++.exe" %FLAGS% -std=c++20 -fuse-ld=lld %W3FLAGS% -DHOD_FORK_HOST=1 -DHOD_WASM_AOT=0 -DHOD_OLD_AI=%HOD_OLD_AI% -Wno-undefined-internal ^
  -I"%FORK%\src\hod\behaviour\proxy\hodproxy\behaviour" -I"%FORK%\src\hod\behaviour" "%~dp0runner.cpp" ^
  "%FORK%\src\hod\items\items.cpp" "%O%\lua\*.o" "%O%\wasm3\*.o" -o "%O%\hodenemy_run.exe" -lkernel32 -lshell32 || goto failed
copy /y "%O%\hodenemy_run.exe" "%D%\hodenemy_run.exe" >nul || goto failed
rmdir /s /q "%O%"
endlocal & exit /b 0
:failed
rmdir /s /q "%O%"
endlocal & exit /b 1
