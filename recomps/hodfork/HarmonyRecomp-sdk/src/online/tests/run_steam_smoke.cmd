@echo off
rem OpenHoD online (F7.3): one-account Steam smoke test. NOT part of run_tests.cmd: it needs Steam running and
rem signed in, and makes a private app-480 lobby for a few seconds. Normal priority. No game files needed.
rem   src\online\tests\run_steam_smoke.cmd [path\to\steam_api64.dll]
rem The DLL defaults to the HoD Tools Mod Loader's copy (tools\modloader\loader_data\steam\steam_api64.dll).
setlocal
set HERE=%~dp0
set REPO=%HERE%..\..\..\
if "%LLVM_BIN%"=="" set LLVM_BIN=%REPO%..\..\..\toolchain\clang+llvm-22.1.8-x86_64-pc-windows-msvc\bin
if "%GNS_OUT%"=="" set GNS_OUT=%REPO%..\gns-out\win-amd64
set DLL=%~1
if "%DLL%"=="" set DLL=%REPO%..\..\..\tools\modloader\loader_data\steam\steam_api64.dll
set VS=C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools
call "%VS%\VC\Auxiliary\Build\vcvars64.bat" >nul || exit /b 1
set OUT=%REPO%out\onlinetests
if not exist "%OUT%" mkdir "%OUT%"
set CL_FLAGS=/nologo /std:c++latest /EHsc /O2 /MD /W3 -Wno-unused-command-line-argument
echo == link steam (one account)
rem Only GNS's headers: the Steam backend calls steam_api64.dll by name and links nothing from GNS.
"%LLVM_BIN%\clang-cl.exe" %CL_FLAGS% /DSTEAMNETWORKINGSOCKETS_STATIC_LINK /I "%GNS_OUT%\include\GameNetworkingSockets" ^
  "%HERE%test_link_steam.cpp" "%HERE%..\link\steam\link_steam.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_link_steam.exe" || exit /b 1
"%OUT%\test_link_steam.exe" "%DLL%" || exit /b 1
exit /b 0
