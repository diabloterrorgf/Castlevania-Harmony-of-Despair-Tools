@echo off
rem Builds the target-strike step test (out\test_bh_strike_step.exe): copies the strike definitions out of
rem tools\hodproxy\features.h (extract_features.py, the names in strike_step_names.txt) and compiles them with the
rem mocks of test_bh_strike_step.cpp. Run the test from tools\hodproxy\tests\harness.
setlocal
set ROOT=%~dp0..\..\..\..\
call "%ROOT%tools\vsenv.cmd" || exit /b 1
set CL="%ROOT%toolchain\clang+llvm-20.1.8-x86_64-pc-windows-msvc\bin\clang++.exe"
if not exist "%~dp0out" mkdir "%~dp0out"
py -3 -I "%~dp0extract_features.py" "%~dp0strike_step_names.txt" "%~dp0out\strike_step_extract.inc" || exit /b 1
%CL% -O1 -std=c++20 -fuse-ld=lld -Wall -Wno-unused-function -Wno-unused-variable -D_CRT_SECURE_NO_WARNINGS ^
  "%~dp0test_bh_strike_step.cpp" -o "%~dp0out\test_bh_strike_step.exe" -lkernel32 || exit /b 1
del "%~dp0out\*.lib" "%~dp0out\*.exp" 2>nul
endlocal
