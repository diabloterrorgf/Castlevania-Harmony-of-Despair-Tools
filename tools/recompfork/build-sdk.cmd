@echo off
rem Build and install the fork's own ReXGlue SDK (recomps\hodfork\rexglue-sdk) into recomps\hodfork\sdk-gfx\win-amd64.
rem Same compiler, CMake and Ninja as build-hodfork.cmd. Normal priority.
rem First it checks for a newer upstream ReXGlue release and, if there is one, tries to move the SDK onto it
rem (sdk_track.py: rebase on a new branch, build, unit tests, game check; the pin moves only if all pass).
rem   build-sdk.cmd [Release|Debug|RelWithDebInfo] [--allow-old-sdk]
rem   --allow-old-sdk  build the pinned SDK without checking upstream (bisects only)
setlocal
set HERE=%~dp0
set ROOT=%HERE%..\..\
set FORK=%ROOT%recomps\hodfork\
set CFG=
set TRACK=
:args
if "%~1"=="" goto argsdone
if /i "%~1"=="--allow-old-sdk" (set TRACK=--allow-old-sdk) else (set CFG=%~1)
shift
goto args
:argsdone
if "%CFG%"=="" set CFG=Release
set VS=C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools
call "%VS%\VC\Auxiliary\Build\vcvars64.bat" >nul || exit /b 1
set PATH=%ROOT%toolchain\clang+llvm-22.1.8-x86_64-pc-windows-msvc\bin;%VS%\Common7\IDE\CommonExtensions\Microsoft\CMake\CMake\bin;%VS%\Common7\IDE\CommonExtensions\Microsoft\CMake\Ninja;%ROOT%.venv\Scripts;%PATH%
py -3 -I "%HERE%sdk_track.py" %TRACK% || exit /b 1
cd /d "%FORK%rexglue-sdk" || exit /b 1
cmake --preset win-amd64 || exit /b 1
if /i "%CFG%"=="Release" set P=release
if /i "%CFG%"=="Debug" set P=debug
if /i "%CFG%"=="RelWithDebInfo" set P=relwithdebinfo
cmake --build --preset win-amd64-%P% || exit /b 1
cmake --install out/build/win-amd64 --config %CFG% --prefix "%FORK%sdk-gfx\win-amd64" || exit /b 1
rem hodfork-sdk-commit.txt: the commit this install was built from (the game's build.py --sdk-dir checks its pin).
py -3 -I "%HERE%sdk_track.py" --write-stamp "%FORK%sdk-gfx\win-amd64" || exit /b 1
echo SDK BUILD OK
exit /b 0
