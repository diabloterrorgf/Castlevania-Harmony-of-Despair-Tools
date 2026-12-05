@echo off
rem The move library in the real behaviour engine (CHARACTER_PARTS_LATER_STEPS.md section 3): write_mod.py writes the test mod
rem as the Mod Loader writes it at Start, then engine_test.cpp (built against the engine's headers with its own patched
rem Lua and wasm3 objects in %TEMP%\hod_moves_engine) loads it with load_mods and drives the seven moves against a mock
rem game. No game, no proxy DLL. The last line is "N passed, M failed". usage: engine.cmd
setlocal
set HERE=%~dp0
set ROOT=%HERE%..\..\..\..\
set BH=%ROOT%tools\hodproxy\behaviour
set LLVM=%ROOT%toolchain\clang+llvm-20.1.8-x86_64-pc-windows-msvc\bin
set OUT=%TEMP%\hod_moves_engine
call "%ROOT%tools\vsenv.cmd" >nul 2>nul || exit /b 1
set /p W3FLAGS=<"%BH%\vendor\flags.txt"
rem (the engine objects are rebuilt each run: the behaviour sources change under a kept cache)
if exist "%OUT%\lua" rmdir /s /q "%OUT%\lua"
if exist "%OUT%\wasm3" rmdir /s /q "%OUT%\wasm3"
if not exist "%OUT%\lua" mkdir "%OUT%\lua"
if not exist "%OUT%\wasm3" mkdir "%OUT%\wasm3"
for %%f in ("%BH%\lua\*.c") do (
  "%LLVM%\clang.exe" -c -O2 -std=c99 -w -D_CRT_SECURE_NO_WARNINGS "%%f" -o "%OUT%\lua\%%~nf.o" || exit /b 1
)
for %%f in ("%BH%\wasm3\*.c") do (
  "%LLVM%\clang.exe" -c -O2 -std=c99 -w %W3FLAGS% -D_CRT_SECURE_NO_WARNINGS "%%f" -o "%OUT%\wasm3\%%~nf.o" || exit /b 1
)
"%LLVM%\clang++.exe" -O1 -std=c++20 -fuse-ld=lld -w %W3FLAGS% -D_CRT_SECURE_NO_WARNINGS "%HERE%engine_test.cpp" ^
  "%OUT%\lua\*.o" "%OUT%\wasm3\*.o" -o "%OUT%\engine_test.exe" -lkernel32 || exit /b 1
del "%OUT%\*.lib" "%OUT%\*.exp" 2>nul
if exist "%OUT%\mod" rmdir /s /q "%OUT%\mod"
"%ROOT%.venv\Scripts\python.exe" -I "%HERE%write_mod.py" "%OUT%\mod" || exit /b 1
"%OUT%\engine_test.exe" "%OUT%\mod"
endlocal & exit /b %ERRORLEVEL%
