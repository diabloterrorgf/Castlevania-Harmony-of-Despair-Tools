@echo off
rem Dev build of the HoD proxy with the release build's flags PLUS the behaviour engine (-DHOD_FEATURE_BEHAVIOUR=1),
rem into tools\hodproxy\tests\harness\out\enemysync_proxy\dxgi.dll (never tools\bin: not for players until reviewed and the user says so).
rem Lua and wasm3 are compiled as C (Lua errors are longjmps: no C++ unwinding through them).
setlocal
set ROOT=%~dp0..\..\..\..\
call "%ROOT%tools\vsenv.cmd" || exit /b 1
set LLVM=%ROOT%toolchain\clang+llvm-20.1.8-x86_64-pc-windows-msvc\bin
set BH=%ROOT%tools\hodproxy\behaviour
set /p W3FLAGS=<"%ROOT%tools\hodproxy\behaviour\vendor\flags.txt"
set O=%~dp0out\enemysync_proxy
if not exist "%O%\lua" mkdir "%O%\lua"
if not exist "%O%\wasm3" mkdir "%O%\wasm3"
for %%f in ("%BH%\lua\*.c") do (
  "%LLVM%\clang.exe" -c -O2 -std=c99 -ffunction-sections -fdata-sections -Wno-unused-function -D_CRT_SECURE_NO_WARNINGS "%%f" -o "%O%\lua\%%~nf.o" || exit /b 1
)
for %%f in ("%BH%\wasm3\*.c") do (
  "%LLVM%\clang.exe" -c -O2 -std=c99 -ffunction-sections -fdata-sections -Wno-unused-function %W3FLAGS% -D_CRT_SECURE_NO_WARNINGS "%%f" -o "%O%\wasm3\%%~nf.o" || exit /b 1
)
"%LLVM%\clang++.exe" -O2 -std=c++20 -shared -static -fuse-ld=lld %W3FLAGS% ^
  -DHOD_FEATURE_REDIRECTS=1 -DHOD_FEATURE_HUB=1 -DHOD_FEATURE_BEHAVIOUR=1 -D_CRT_SECURE_NO_WARNINGS -DUNICODE -D_UNICODE ^
  "%ROOT%tools\hodproxy\hodproxy.cpp" "%O%\lua\*.o" "%O%\wasm3\*.o" -o "%O%\dxgi.dll" "-Wl,/DEF:%ROOT%tools\hodproxy\dxgi.def" ^
  -Wl,/OPT:REF -Wl,/NODEFAULTLIB:msvcrt.lib -llibcmt -lkernel32 || exit /b 1
del "%O%\dxgi.lib" "%O%\dxgi.exp" 2>nul
endlocal
