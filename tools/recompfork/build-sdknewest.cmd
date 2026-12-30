@echo off
rem Build the sdk-newest worktree (recomps\hodfork\HarmonyRecomp-sdk) against the fork's own ReXGlue v0.14 SDK
rem (recomps\hodfork\sdk-gfx\win-amd64, built by build-sdk.cmd). Clang 22 (ReXGlue v0.14 needs 22+ on Windows).
rem   build-sdknewest.cmd [build.py options]     e.g. --codegen-only, --install-to DIR
setlocal
set HERE=%~dp0
set ROOT=%HERE%..\..\
set FORK=%ROOT%recomps\hodfork\
set VS=C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools
call "%VS%\VC\Auxiliary\Build\vcvars64.bat" >nul || exit /b 1
set PATH=%ROOT%toolchain\clang+llvm-22.1.8-x86_64-pc-windows-msvc\bin;%VS%\Common7\IDE\CommonExtensions\Microsoft\CMake\CMake\bin;%VS%\Common7\IDE\CommonExtensions\Microsoft\CMake\Ninja;%ROOT%.venv\Scripts;%PATH%
rem Warns when a newer ReXGlue release is out than the SDK pin. build.py --sdk-dir checks sdk-gfx's
rem hodfork-sdk-commit.txt (written by build-sdk.cmd) against the checkout's sdk-pin.txt and stops on a mismatch.
py -3 -I "%HERE%sdk_track.py" --check-only
cd /d "%FORK%HarmonyRecomp-sdk" || exit /b 1
python scripts\build.py --sdk-dir "%FORK%sdk-gfx\win-amd64" %* || exit /b 1
exit /b 0
