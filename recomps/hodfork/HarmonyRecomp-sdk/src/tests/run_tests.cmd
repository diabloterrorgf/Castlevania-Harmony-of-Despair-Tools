@echo off
rem harmonyrecomp app: offline tests (no game files, no SDK needed). Normal priority.
rem   src\tests\run_tests.cmd
rem Uses the same clang as the v0.14 game build (Clang 22 beside the HoD Map Editor checkout); LLVM_BIN overrides it.
setlocal
set HERE=%~dp0
set REPO=%HERE%..\..\
if "%LLVM_BIN%"=="" set LLVM_BIN=%REPO%..\..\..\toolchain\clang+llvm-22.1.8-x86_64-pc-windows-msvc\bin
set VS=C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools
call "%VS%\VC\Auxiliary\Build\vcvars64.bat" >nul || exit /b 1
set OUT=%REPO%out\apptests
if not exist "%OUT%" mkdir "%OUT%"
echo == config migration
"%LLVM_BIN%\clang-cl.exe" /nologo /std:c++latest /EHsc /O2 /MD /W3 -Wno-unused-command-line-argument -Wno-deprecated-literal-operator ^
  /I "%HERE%.." "%HERE%test_config_migration.cpp" "%HERE%..\config_migration.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_config_migration.exe" || exit /b 1
"%OUT%\test_config_migration.exe" "%OUT%\cfgmig_work" || exit /b 1
echo == the program's names, and what it takes over from the old ones
"%LLVM_BIN%\clang-cl.exe" /nologo /std:c++latest /EHsc /O2 /MD /W3 -Wno-unused-command-line-argument ^
  /I "%HERE%.." "%HERE%test_names.cpp" "%HERE%..\names.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_names.exe" || exit /b 1
"%OUT%\test_names.exe" "%OUT%\names_work" || exit /b 1
echo == where the saves go (its cases are also HoD Tools': tools\hodlib\test_saveplace.py)
"%LLVM_BIN%\clang-cl.exe" /nologo /std:c++latest /EHsc /O2 /MD /W3 -Wno-unused-command-line-argument ^
  /I "%HERE%.." "%HERE%test_save_place.cpp" "%HERE%..\save_place.cpp" "%HERE%..\names.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_save_place.exe" || exit /b 1
"%OUT%\test_save_place.exe" "%HERE%save_place_cases.txt" "%OUT%\saveplace_work" || exit /b 1
echo == pad remap
"%LLVM_BIN%\clang-cl.exe" /nologo /std:c++latest /EHsc /O2 /MD /W3 -Wno-unused-command-line-argument ^
  /I "%HERE%.." "%HERE%test_pad_remap.cpp" "%HERE%..\pad_remap.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_pad_remap.exe" || exit /b 1
"%OUT%\test_pad_remap.exe" || exit /b 1
echo == graphics page model
"%LLVM_BIN%\clang-cl.exe" /nologo /std:c++latest /EHsc /O2 /MD /W3 -Wno-unused-command-line-argument ^
  /I "%HERE%.." "%HERE%test_graphics_page.cpp" "%HERE%..\graphics_page.cpp" "%HERE%..\hod\texts.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_graphics_page.exe" || exit /b 1
"%OUT%\test_graphics_page.exe" || exit /b 1
echo == sound settings' output device
"%LLVM_BIN%\clang-cl.exe" /nologo /std:c++latest /EHsc /O2 /MD /W3 -Wno-unused-command-line-argument ^
  /I "%HERE%.." "%HERE%test_sound_page.cpp" "%HERE%..\sound_page.cpp" "%HERE%..\hod\texts.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_sound_page.exe" || exit /b 1
"%OUT%\test_sound_page.exe" || exit /b 1
echo == online page model
"%LLVM_BIN%\clang-cl.exe" /nologo /std:c++latest /EHsc /O2 /MD /W3 -Wno-unused-command-line-argument ^
  /I "%HERE%.." "%HERE%test_online_page.cpp" "%HERE%..\online_page.cpp" "%HERE%..\hod\texts.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_online_page.exe" || exit /b 1
"%OUT%\test_online_page.exe" || exit /b 1
echo == picture shapes (widescreen math)
"%LLVM_BIN%\clang-cl.exe" /nologo /std:c++latest /EHsc /O2 /MD /W3 -Wno-unused-command-line-argument ^
  /I "%HERE%.." "%HERE%test_widescreen.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_widescreen.exe" || exit /b 1
"%OUT%\test_widescreen.exe" || exit /b 1
echo == crash log: frames named from a linker map (a made-up map; HOD_CRASH_MAP=path also reads a real one)
"%LLVM_BIN%\clang-cl.exe" /nologo /std:c++latest /EHsc /O2 /MD /W3 -Wno-unused-command-line-argument ^
  /I "%HERE%.." "%HERE%test_crash_map.cpp" "%HERE%..\crash_map.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_crash_map.exe" || exit /b 1
if defined HOD_CRASH_MAP ("%OUT%\test_crash_map.exe" "%HOD_CRASH_MAP%" || exit /b 1) else ("%OUT%\test_crash_map.exe" || exit /b 1)
exit /b 0
