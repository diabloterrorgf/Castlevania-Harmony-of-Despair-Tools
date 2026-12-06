@echo off
rem G1: builds out\hodwasmprep.exe (the proxy's own precheck + injection pass as a command, normal and --pure) and
rem out\test_bh_inject.exe (the C side of tools\hodlib\test_wasminject.py's differential test).
setlocal
set ROOT=%~dp0..\..\..\..\
call "%ROOT%tools\vsenv.cmd" >nul 2>nul
if not exist "%~dp0out" mkdir "%~dp0out"
set LLVM=%ROOT%toolchain\clang+llvm-20.1.8-x86_64-pc-windows-msvc\bin
"%LLVM%\clang++.exe" -O1 -std=c++20 -fuse-ld=lld -D_CRT_SECURE_NO_WARNINGS ^
  "%ROOT%tools\hodproxy\behaviour\wamr\hodwasmprep.cpp" -o "%~dp0out\hodwasmprep.exe" || exit /b 1
"%LLVM%\clang++.exe" -O1 -std=c++20 -fuse-ld=lld -Wall -Wno-unused-function -D_CRT_SECURE_NO_WARNINGS ^
  "%~dp0test_bh_inject.cpp" -o "%~dp0out\test_bh_inject.exe" || exit /b 1
del "%~dp0out\*.lib" "%~dp0out\*.exp" 2>nul
endlocal
