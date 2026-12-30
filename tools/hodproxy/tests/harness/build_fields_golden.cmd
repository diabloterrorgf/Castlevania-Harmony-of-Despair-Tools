@echo off
rem Builds the A2 golden test (out\test_bh_fields_golden.exe, spec v0.30 G): copies the enemy and shot thunks out of
rem tools\hodproxy\features.h (extract_features.py, the names in golden\a2_names.txt) and compiles them with the stubs
rem of test_bh_fields_golden.cpp. Run the test from tools\hodproxy\tests\harness.
rem   build_fields_golden.cmd FORK_TREE     also builds out\fields_golden_fork.exe, the OpenHoD form (-DHOD_FORK_HOST=1),
rem with the tree's own item and Character Select list code linked in
setlocal
set ROOT=%~dp0..\..\..\..\
call "%ROOT%tools\vsenv.cmd" || exit /b 1
if not defined HOD_TOOLCHAIN set "HOD_TOOLCHAIN=%ROOT%toolchain"
set CL="%HOD_TOOLCHAIN%\clang+llvm-20.1.8-x86_64-pc-windows-msvc\bin\clang++.exe"
if not exist "%~dp0out" mkdir "%~dp0out"
py -3 -I "%~dp0extract_features.py" "%~dp0golden\a2_names.txt" "%~dp0out\a2_extract.inc" || exit /b 1
%CL% -O1 -std=c++20 -fuse-ld=lld -Wall -Wno-unused-function -Wno-unused-variable -D_CRT_SECURE_NO_WARNINGS ^
  "%~dp0test_bh_fields_golden.cpp" -o "%~dp0out\test_bh_fields_golden.exe" -lkernel32 || exit /b 1
rem (texts.cpp: what select.cpp says, in the game's language; a fork tree from 2026-12-22 on)
set "TEXTS="
if not "%~1"=="" if exist "%~f1\src\hod\texts.cpp" set TEXTS="%~f1\src\hod\texts.cpp"
if not "%~1"=="" %CL% -O1 -std=c++20 -fuse-ld=lld -Wall -Wno-unused-function -Wno-unused-variable -D_CRT_SECURE_NO_WARNINGS ^
  -DHOD_FORK_HOST=1 -DNOMINMAX -I "%~f1\src" -I "%~f1\src\hod\behaviour\proxy\hodproxy\behaviour" -include "%~f1\src\hod\behaviour\bh_itemext.h" ^
  "%~dp0test_bh_fields_golden.cpp" "%~f1\src\hod\items\items.cpp" "%~f1\src\hod\chars\select.cpp" ^
  "%~f1\src\hod\chars\chars.cpp" "%~f1\src\hod\chars\modules.cpp" "%~f1\src\hod\ids\uuid.cpp" "%~f1\src\hod\ids\json_min.cpp" %TEXTS% -o "%~dp0out\fields_golden_fork.exe" -lkernel32 || exit /b 1
del "%~dp0out\*.lib" "%~dp0out\*.exp" 2>nul
endlocal
