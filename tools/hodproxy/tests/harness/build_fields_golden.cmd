@echo off
rem Builds the A2 golden test (out\test_bh_fields_golden.exe, spec v0.30 G): copies the enemy and shot thunks out of
rem tools\hodproxy\features.h (extract_features.py, the names in golden\a2_names.txt) and compiles them with the stubs
rem of test_bh_fields_golden.cpp. Run the test from tools\hodproxy\tests\harness.
setlocal
set ROOT=%~dp0..\..\..\..\
call "%ROOT%tools\vsenv.cmd" || exit /b 1
set CL="%ROOT%toolchain\clang+llvm-20.1.8-x86_64-pc-windows-msvc\bin\clang++.exe"
if not exist "%~dp0out" mkdir "%~dp0out"
py -3 -I "%~dp0extract_features.py" "%~dp0golden\a2_names.txt" "%~dp0out\a2_extract.inc" || exit /b 1
%CL% -O1 -std=c++20 -fuse-ld=lld -Wall -Wno-unused-function -Wno-unused-variable -D_CRT_SECURE_NO_WARNINGS ^
  "%~dp0test_bh_fields_golden.cpp" -o "%~dp0out\test_bh_fields_golden.exe" -lkernel32 || exit /b 1
del "%~dp0out\*.lib" "%~dp0out\*.exp" 2>nul
endlocal
