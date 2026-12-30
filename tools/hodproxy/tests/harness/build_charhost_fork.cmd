@echo off
rem Builds test_charhost_fork.cpp (out\test_charhost_fork.exe): as build_charhost.cmd (run that first), in OpenHoD's form.
rem   build_charhost_fork.cmd FORK_CHECKOUT
setlocal
if "%~1"=="" (echo usage: build_charhost_fork.cmd FORK_CHECKOUT & exit /b 1)
set ROOT=%~dp0..\..\..\..\
call "%ROOT%tools\vsenv.cmd" || exit /b 1
if not defined LLVM set LLVM=%ROOT%toolchain\clang+llvm-20.1.8-x86_64-pc-windows-msvc\bin
set /p W3FLAGS=<"%ROOT%tools\hodproxy\behaviour\vendor\flags.txt"
set FB=%~1\src\hod\behaviour
"%LLVM%\clang++.exe" -O1 -std=c++20 -fuse-ld=lld -Wall -Wno-unused-function -Wno-undefined-internal -DHOD_FORK_HOST=1 -DNOMINMAX %W3FLAGS% ^
  -D_CRT_SECURE_NO_WARNINGS -I"%FB%\proxy\hodproxy\behaviour" -I"%FB%" "%~dp0test_charhost_fork.cpp" "%~1\src\hod\items\items.cpp" ^
  "%~dp0out\lua\*.o" "%~dp0out\wasm3\*.o" -o "%~dp0out\test_charhost_fork.exe" -lkernel32 || exit /b 1
endlocal
