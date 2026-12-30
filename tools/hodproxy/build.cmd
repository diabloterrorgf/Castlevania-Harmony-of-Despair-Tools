@echo off
rem Build tools\bin\hodproxy\dxgi.dll (the HoD proxy: lets content packages bring enemy modules to HarmonyRecomp)
rem with the portable LLVM in toolchain\ and the MSVC libraries from Visual Studio's C++ build tools (found by tools\vsenv.cmd).
rem From 0.5.0-SUPERALPHA the release proxy has the game mods' features (the user, 2026-11-25): the file redirects
rem (HOD_FEATURE_REDIRECTS: the Mod Loader's overlays) and the feature hub (HOD_FEATURE_HUB: Nathan, the card icon, the
rem engine kinds, and the extra modules.txt lines for player modules and mods' shot modules).
rem From K7 (2026-12-01) it also has the behaviour engine (HOD_FEATURE_BEHAVIOUR: Lua + WebAssembly mods; the built-in
rem Glyphs, Shield Rod and Familiars are behaviour mods), with the same flags as the dev build tools\hodproxy\tests\harness\
rem build_proxy.cmd. Lua and wasm3 are compiled as C (Lua errors are longjmps: no C++ unwinding through them).
rem From 2026-12-01 (WASM_LOADTIME_COMPILE.md C2/C3, in-game B5 met) it also has the compiled WASM tier (HOD_WASM_AOT:
rem WAMR 2.4.6's AOT runtime from behaviour\wamr\src, built by behaviour\wamr\build_wamr.cmd with the W2/W3 platform
rem layer, the same as tools\hodproxy\tests\harness\build_proxy_aot.cmd). It runs a module compiled only when the Mod Loader's Start
rem compiled it (tools\bin\wamr's hodwasmprep + wamrc, hodlib\aotcache.py) and set HOD_WASM_AOT_DIR; else wasm3.
rem Each still runs only when the Mod Loader's Start sets its variable (HOD_REDIRECTS, HOD_FEATURES, HOD_BEHAVIOUR).
rem From the release after 0.5.5 it leaves out the compiled Nathan (HOD_RETIRED_NATHAN: nathan.h's nathan-dss and the
rem legacy card-icon feature; user, 2026-12-01: no compiled Dana mods, nothing mod-specific in the proxy; nathan.hodmod
rem is the host-only Nathan in Lua). tools\hodlib\proxyrelease.py checks the DLL holds no such feature.
rem   build.cmd [output folder] [object folder]
rem Defaults: tools\bin\hodproxy, and a new %TEMP%\hodproxy_build_* (deleted after; a given object folder is kept, for the checks).
setlocal
set ROOT=%~dp0..\..\
call "%ROOT%tools\vsenv.cmd" || exit /b 1
set LLVM=%ROOT%toolchain\clang+llvm-20.1.8-x86_64-pc-windows-msvc\bin
set BH=%~dp0behaviour
set /p W3FLAGS=<"%BH%\vendor\flags.txt"
set WI=%BH%\wamr\src\core\iwasm\include
set D=%~1
if "%D%"=="" set D=%ROOT%tools\bin\hodproxy
call "%~dp0..\ownbin.cmd" "%D%" || exit /b 1
set O=%~2
set KEEP=1
if "%O%"=="" set KEEP=
if "%O%"=="" set O=%TEMP%\hodproxy_build_%RANDOM%%RANDOM%
rem Guard (2026-12-07): both folders must be inside the project or %TEMP%. An unquoted path with a space ("C:\Program
rem Files\...") is cut at the space, and the build then made C:\Program and kept its objects there; the rmdir below
rem would also delete whatever folder such a cut path names.
for %%i in ("%ROOT%.") do set "ROOTF=%%~fi"
for %%i in ("%TEMP%\.") do set "TEMPF=%%~fi"
call :inside "%D%" || exit /b 1
call :inside "%O%" || exit /b 1
if exist "%O%" rmdir /s /q "%O%"
mkdir "%O%\lua" "%O%\wasm3" || exit /b 1
for %%f in ("%BH%\lua\*.c") do (
  "%LLVM%\clang.exe" -c -O2 -std=c99 -ffunction-sections -fdata-sections -Wno-unused-function -D_CRT_SECURE_NO_WARNINGS "%%f" -o "%O%\lua\%%~nf.o" || exit /b 1
)
for %%f in ("%BH%\wasm3\*.c") do (
  "%LLVM%\clang.exe" -c -O2 -std=c99 -ffunction-sections -fdata-sections -Wno-unused-function %W3FLAGS% -D_CRT_SECURE_NO_WARNINGS "%%f" -o "%O%\wasm3\%%~nf.o" || exit /b 1
)
call "%BH%\wamr\build_wamr.cmd" "" "%O%\wamr" || exit /b 1
if not exist "%D%" mkdir "%D%"
"%LLVM%\clang++.exe" -O2 -std=c++20 -shared -static -fuse-ld=lld %W3FLAGS% -DHOD_WASM_AOT=1 -I"%WI%" ^
  -DHOD_FEATURE_REDIRECTS=1 -DHOD_FEATURE_HUB=1 -DHOD_FEATURE_BEHAVIOUR=1 -DHOD_RETIRED_NATHAN=1 ^
  -D_CRT_SECURE_NO_WARNINGS -DUNICODE -D_UNICODE ^
  "%~dp0hodproxy.cpp" "%O%\lua\*.o" "%O%\wasm3\*.o" "%O%\wamr\*.o" "%O%\wamr\*.obj" -o "%D%\dxgi.dll" "-Wl,/DEF:%~dp0dxgi.def" ^
  -Wl,/OPT:REF -Wl,/NODEFAULTLIB:msvcrt.lib -llibcmt -lkernel32 || exit /b 1
del "%D%\dxgi.lib" "%D%\dxgi.exp" 2>nul
if not defined KEEP rmdir /s /q "%O%" 2>nul
rem (the objects' cleanup can't fail a build that linked: a file still held by a scanner only stays behind in %TEMP%)
endlocal & exit /b 0

:inside
rem :inside FOLDER -> exit 0 when FOLDER is the project (ROOTF), %TEMP% (TEMPF) or a folder below one of them.
call :under "%~f1" "%ROOTF%" && exit /b 0
call :under "%~f1" "%TEMPF%" && exit /b 0
echo hodproxy build: refused folder "%~f1": it must be inside the project (%ROOTF%) or %%TEMP%% (%TEMPF%); quote paths with spaces. 1>&2
exit /b 1

:under
rem :under PATH BASE -> exit 0 when PATH is BASE or below it (case-insensitive prefix BASE\ of PATH\).
setlocal EnableDelayedExpansion
set "P=%~1\"
set "B=%~2\"
set "S=!B!#"
set N=0
for %%k in (4096 2048 1024 512 256 128 64 32 16 8 4 2 1) do if "!S:~%%k,1!" NEQ "" (set /a N+=%%k & set "S=!S:~%%k!")
for %%n in (!N!) do if /i "!P:~0,%%n!"=="!B!" (endlocal & exit /b 0)
endlocal & exit /b 1
