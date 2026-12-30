@echo off
rem The behaviour engine's loader, events and game suites in their OpenHoD form (-DHOD_FORK_HOST=1), and beside them the
rem same suites in the proxy's form: script values, docs/research/OPENHOD_SCRIPT_VALUES_PLAN.md step 1.
rem   build_fork.cmd FORK_TREE [suite ...]      suites: loader events game api1 values manymods enemyscript (none named: all of them)
rem FORK_TREE: an OpenHoD checkout; its fork-only headers (src\hod\behaviour\bh_*.h) are found through -I, so the engine
rem compiled is THIS tree's tools\hodproxy, not the fork's vendored copy. HOD_TOOLCHAIN: the folder with clang+llvm-20.1.8
rem (this tree's toolchain\ when not set; a worktree has none). Objects and programs go to out\fork. Run the suites from
rem this folder: run_fork.py does, and compares each one's failures with golden\fork_known.txt.
setlocal enabledelayedexpansion
set "ROOT=%~dp0..\..\..\..\"
if "%~1"=="" (echo usage: build_fork.cmd FORK_TREE [suite ...] & exit /b 2)
set "FORK=%~f1"
if not exist "%FORK%\src\hod\behaviour\bh_itemext.h" (echo not an OpenHoD checkout: %FORK% & exit /b 2)
if not defined HOD_TOOLCHAIN set "HOD_TOOLCHAIN=%ROOT%toolchain"
call "%ROOT%tools\vsenv.cmd" || exit /b 1
set "LLVM=%HOD_TOOLCHAIN%\clang+llvm-20.1.8-x86_64-pc-windows-msvc\bin"
set "BH=%ROOT%tools\hodproxy\behaviour"
set "O=%~dp0out\fork"
set /p W3FLAGS=<"%BH%\vendor\flags.txt"
set SUITES=%2 %3 %4 %5 %6 %7
if "%~2"=="" set SUITES=loader events game api1 values manymods enemyscript
if not exist "%O%\lua" mkdir "%O%\lua"
if not exist "%O%\wasm3" mkdir "%O%\wasm3"
rem (always: an object from an older engine doesn't link with this one, or links and tests the old one; about 10 s)
for %%f in ("%BH%\lua\*.c") do (
  "%LLVM%\clang.exe" -c -O2 -std=c99 -Wno-unused-function -D_CRT_SECURE_NO_WARNINGS "%%f" -o "%O%\lua\%%~nf.o" || exit /b 1
)
if not exist "%O%\wasm3\m3_env.o" for %%f in ("%BH%\wasm3\*.c") do (
  "%LLVM%\clang.exe" -c -O2 -std=c99 -Wno-unused-function %W3FLAGS% -D_CRT_SECURE_NO_WARNINGS "%%f" -o "%O%\wasm3\%%~nf.o" || exit /b 1
)
rem the suites read their WebAssembly modules from out\
set WF=--target=wasm32 -mcpu=mvp -O2 -nostdlib -fno-builtin -Wl,--no-entry -Wl,--allow-undefined -Wl,--initial-memory=131072 -Wl,--max-memory=16777216
for %%m in (testmod evmod objmod ansmod recmod dbgmod bodyart boxes mastery enemyw skills addstatus equip grant menutext anchor menuitems itemname hurtbox hurtbox_touch smallcalls menudraw menuvalue solid texture values puremod manycounts enemysnort netmod) do (
  if exist "%~dp0wasm_test\%%m.c" "%LLVM%\clang.exe" %WF% "%~dp0wasm_test\%%m.c" -o "%~dp0out\%%m.wasm" || exit /b 1
)
"%LLVM%\clang.exe" %WF% "%BH%\proof\proof-refectio-wasm\main.c" -o "%~dp0out\proof-refectio-wasm.wasm" || exit /b 1
set CF=-O1 -std=c++20 -fuse-ld=lld -Wall -Wno-unused-function %W3FLAGS% -D_CRT_SECURE_NO_WARNINGS
rem (a program of an earlier run may not stand in for one that no longer builds: run_fork.py counts a missing one as failed)
for %%s in (%SUITES%) do del "%O%\fork_%%s.exe" "%O%\proxy_%%s.exe" 2>nul
for %%s in (%SUITES%) do (
  echo == %%s
  "%LLVM%\clang++.exe" %CF% -DHOD_FORK_HOST=1 -DNOMINMAX -DHOD_SUITE_%%s=1 -Wno-undefined-internal -DHOD_SUITE=\"test_bh_%%s.cpp\" ^
    -I"%FORK%\src\hod\behaviour\proxy\hodproxy\behaviour" -I"%FORK%\src\hod\behaviour" ^
    "%~dp0fork_suite.cpp" "%FORK%\src\hod\items\items.cpp" "%O%\lua\*.o" "%O%\wasm3\*.o" -o "%O%\fork_%%s.exe" -lkernel32 || exit /b 1
  if not "%%s"=="values" if not "%%s"=="enemyscript" "%LLVM%\clang++.exe" %CF% "%~dp0test_bh_%%s.cpp" "%O%\lua\*.o" "%O%\wasm3\*.o" -o "%O%\proxy_%%s.exe" -lkernel32 || exit /b 1
)
del "%O%\*.lib" "%O%\*.exp" 2>nul
endlocal
