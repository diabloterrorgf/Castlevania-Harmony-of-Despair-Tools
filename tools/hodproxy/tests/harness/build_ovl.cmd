@echo off
rem Builds the overlay layer's tests (B-api-screen-text-zoom, 2026-12-12: out\test_ovl_raster.exe for ovl_raster.h and
rem out\test_ovl_d3d12.exe for ovl_d3d12.h on a WARP D3D12 device). Run them from tools\hodproxy\tests\harness.
setlocal
set ROOT=%~dp0..\..\..\..\
call "%ROOT%tools\vsenv.cmd" || exit /b 1
if not exist "%~dp0out" mkdir "%~dp0out"
set LLVM=%ROOT%toolchain\clang+llvm-20.1.8-x86_64-pc-windows-msvc\bin
"%LLVM%\clang++.exe" -O1 -std=c++20 -fuse-ld=lld -Wall -Wno-unused-function -D_CRT_SECURE_NO_WARNINGS ^
  "%~dp0test_ovl_raster.cpp" -o "%~dp0out\test_ovl_raster.exe" -lkernel32 || exit /b 1
"%LLVM%\clang++.exe" -O1 -std=c++20 -fuse-ld=lld -Wall -Wno-unused-function -D_CRT_SECURE_NO_WARNINGS ^
  "%~dp0test_ovl_d3d12.cpp" -o "%~dp0out\test_ovl_d3d12.exe" -lkernel32 -luser32 || exit /b 1
"%LLVM%\clang++.exe" -O1 -std=c++20 -fuse-ld=lld -Wall -Wno-unused-function -D_CRT_SECURE_NO_WARNINGS ^
  "%~dp0test_ovl_font.cpp" -o "%~dp0out\test_ovl_font.exe" -lkernel32 || exit /b 1
del "%~dp0out\test_ovl_raster.lib" "%~dp0out\test_ovl_raster.exp" "%~dp0out\test_ovl_d3d12.lib" "%~dp0out\test_ovl_d3d12.exp" "%~dp0out\test_ovl_font.lib" "%~dp0out\test_ovl_font.exp" 2>nul
endlocal
