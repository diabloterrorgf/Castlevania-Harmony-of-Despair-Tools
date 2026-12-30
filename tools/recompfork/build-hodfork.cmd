@echo off
rem Build our HarmonyRecomp fork ("hodfork", docs/research/RECOMP_FORK_PLAN.md) and install it.
rem   tools\recompfork\build-hodfork.cmd INSTALL_DIR [--tree DIR] [--allow-old-sdk] [extra build.py options]
rem   --allow-old-sdk  passed to build-sdk.cmd: no check for a newer ReXGlue (bisects only)
rem   --tree DIR   the fork checkout to build (default recomps\hodfork\HarmonyRecomp; the v0.14 worktree is
rem                recomps\hodfork\HarmonyRecomp-sdk). A worktree without its own game\ or dlc\ builds from the main
rem                checkout's (--game / --dlc-dir, unless given: tree_defaults.py), so the title update is kept.
rem After the build, an install with no user\0000000000000000 gets the official DLC content copied from the fork's
rem base install recomps\hodfork\game (kits need its headers before the game's first start: tree_defaults.py).
rem The checkout's sdk-pin.txt picks the SDK: url=hodfork:rexglue-sdk (our SDK fork on ReXGlue v0.14, F7b; or the
rem older url=https://github.com/rexglue/rexglue-sdk) checks that recomps\hodfork\rexglue-sdk is at the pinned commit
rem (stops if not: the pin moves only by hand, sdk_track.py --sync-game-pin), builds that SDK with build-sdk.cmd
rem into recomps\hodfork\sdk-gfx (stamped with its commit, which build.py checks) and uses Clang 22; any other
rem url keeps Clang 20.1.8 + the prebuilt v0.8 recomps\hodfork\sdk (main until F7b P9).
rem Layout (recomps\ is git-ignored):
rem   recomps\hodfork\HarmonyRecomp\   the fork's own git repo (branches main / upstream; remote upstream = the older PC build, push disabled)
rem       game\ dlc\                   copies of the XBLA package and DLC + title update 2 (never shared)
rem   recomps\hodfork\sdk\win-amd64\   the prebuilt ReXGlue SDK (a copy of the SDK's out\install)
rem   recomps\hodfork\release.txt      the version the game shows (e.g. v0.6.0-hod.0)
rem Same compiler, CMake and Ninja as the older PC build's script. Normal priority (user rule: never lower a process's CPU priority).
rem After the install, tools\recompfork\write_stamp.py writes hodfork.json beside the exe.
setlocal
set HERE=%~dp0
set ROOT=%HERE%..\..\
set FORK=%ROOT%recomps\hodfork\
if "%~1"=="" (
  echo usage: build-hodfork.cmd INSTALL_DIR [build.py options]
  exit /b 2
)
set INSTALL=%~f1
shift
set TREE=%FORK%HarmonyRecomp
set EXTRA=
set SDKOPT=
:args
if "%~1"=="" goto run
if /i "%~1"=="--allow-old-sdk" (
  set SDKOPT=--allow-old-sdk
  shift
  goto args
)
if /i "%~1"=="--tree" if "%~2"=="" (
  echo --tree needs a folder
  exit /b 2
)
if /i "%~1"=="--tree" (
  set TREE=%~f2
  shift
  shift
  goto args
)
set EXTRA=%EXTRA% %1
shift
goto args
:run
set CLANG=clang+llvm-20.1.8-x86_64-pc-windows-msvc
set SDKDIR=%FORK%sdk\win-amd64
py -3 -I "%HERE%sdk_track.py" --uses-newest "%TREE%\sdk-pin.txt"
if errorlevel 1 goto toolchain
py -3 -I "%HERE%sdk_track.py" --check-game-pin "%TREE%\sdk-pin.txt" || exit /b 1
call "%HERE%build-sdk.cmd" %SDKOPT% || exit /b 1
rem Again: build-sdk.cmd moves the checkout to a newer upstream release when one passes its checks; the game
rem then needs a session to move its pin (sdk_track.py --sync-game-pin) or the pinned commit checked out again.
py -3 -I "%HERE%sdk_track.py" --check-game-pin "%TREE%\sdk-pin.txt" || exit /b 1
set CLANG=clang+llvm-22.1.8-x86_64-pc-windows-msvc
set SDKDIR=%FORK%sdk-gfx\win-amd64
:toolchain
set VS=C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools
call "%VS%\VC\Auxiliary\Build\vcvars64.bat" >nul || exit /b 1
set PATH=%ROOT%toolchain\%CLANG%\bin;%VS%\Common7\IDE\CommonExtensions\Microsoft\CMake\CMake\bin;%VS%\Common7\IDE\CommonExtensions\Microsoft\CMake\Ninja;%ROOT%.venv\Scripts;%PATH%
rem T-recomp-build-worktree-dlc: a worktree's missing game\ and dlc\ come from the main checkout.
python -I "%HERE%tree_defaults.py" options "%TREE%" %EXTRA% >nul || exit /b 1
set DEFAULTS=
for /f "delims=" %%o in ('python -I "%HERE%tree_defaults.py" options "%TREE%" %EXTRA% 2^>nul') do set DEFAULTS=%%o
cd /d "%TREE%" || exit /b 1
python scripts\build.py --sdk-dir "%SDKDIR%" --install-to "%INSTALL%" %DEFAULTS% %EXTRA% || exit /b 1
python -I "%HERE%tree_defaults.py" install-dlc "%INSTALL%" || exit /b 1
python -I "%HERE%write_stamp.py" "%INSTALL%" --repo "%TREE%" || exit /b 1
rem F7.3: steam_api64.dll (the Mod Loader's copy, never committed) + steam_appid.txt (480) beside the exe.
python -I "%HERE%ship_steam.py" "%INSTALL%" || exit /b 1
exit /b 0
