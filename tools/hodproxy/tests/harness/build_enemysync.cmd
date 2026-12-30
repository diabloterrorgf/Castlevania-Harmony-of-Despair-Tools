@echo off
setlocal
set ROOT=%~dp0..\..\..\..\
call "%ROOT%tools\vsenv.cmd" || exit /b 1
if not exist "%~dp0out" mkdir "%~dp0out"
set LLVM=%ROOT%toolchain\clang+llvm-20.1.8-x86_64-pc-windows-msvc\bin
"%LLVM%\clang++.exe" -std=c++20 -O1 -Wall -D_CRT_SECURE_NO_WARNINGS "%ROOT%tools\hodproxy\test_enemysync.cpp" -o "%~dp0out\test_enemysync.exe" || exit /b 1
"%LLVM%\clang++.exe" -std=c++20 -O1 -Wall -DHOD_FORK_HOST=1 -D_CRT_SECURE_NO_WARNINGS "%ROOT%tools\hodproxy\test_enemysync.cpp" -o "%~dp0out\test_enemysync_fork.exe" || exit /b 1
endlocal
