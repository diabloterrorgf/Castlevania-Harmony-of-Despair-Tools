@echo off
rem C2: the dev proxy with the AOT tier (build_proxy.cmd's flags plus -DHOD_WASM_AOT=1 and WAMR's AOT runtime from
rem tools\hodproxy\behaviour\wamr\build_wamr.cmd) into out\proxy_aot\dxgi.dll. Never tools\bin. The tier still needs
rem the run-time flag HOD_WASM_AOT_DIR (bh_wasm_aot.h); without it the proxy runs WASM on wasm3 only.
setlocal
set ROOT=%~dp0..\..\..\..\
call "%ROOT%tools\vsenv.cmd" >nul 2>nul || exit /b 1
set LLVM=%ROOT%toolchain\clang+llvm-20.1.8-x86_64-pc-windows-msvc\bin
set BH=%ROOT%tools\hodproxy\behaviour
set /p W3FLAGS=<"%BH%\vendor\flags.txt"
set WI=%ROOT%tools\hodproxy\behaviour\wamr\src\core\iwasm\include
set O=%~dp0out\proxy_aot
if not exist "%O%\lua" mkdir "%O%\lua"
if not exist "%O%\wasm3" mkdir "%O%\wasm3"
for %%f in ("%BH%\lua\*.c") do (
  "%LLVM%\clang.exe" -c -O2 -std=c99 -ffunction-sections -fdata-sections -Wno-unused-function -D_CRT_SECURE_NO_WARNINGS "%%f" -o "%O%\lua\%%~nf.o" || exit /b 1
)
for %%f in ("%BH%\wasm3\*.c") do (
  "%LLVM%\clang.exe" -c -O2 -std=c99 -ffunction-sections -fdata-sections -Wno-unused-function %W3FLAGS% -D_CRT_SECURE_NO_WARNINGS "%%f" -o "%O%\wasm3\%%~nf.o" || exit /b 1
)
call "%BH%\wamr\build_wamr.cmd" "" "%O%\wamr" || exit /b 1
"%LLVM%\clang++.exe" -O2 -std=c++20 -shared -static -fuse-ld=lld %W3FLAGS% -DHOD_WASM_AOT=1 -I"%WI%" ^
  -DHOD_FEATURE_REDIRECTS=1 -DHOD_FEATURE_HUB=1 -DHOD_FEATURE_BEHAVIOUR=1 -D_CRT_SECURE_NO_WARNINGS -DUNICODE -D_UNICODE ^
  "%ROOT%tools\hodproxy\hodproxy.cpp" "%O%\lua\*.o" "%O%\wasm3\*.o" "%O%\wamr\*.o" "%O%\wamr\*.obj" -o "%O%\dxgi.dll" ^
  "-Wl,/DEF:%ROOT%tools\hodproxy\dxgi.def" -Wl,/OPT:REF -Wl,/NODEFAULTLIB:msvcrt.lib -llibcmt -lkernel32 || exit /b 1
del "%O%\dxgi.lib" "%O%\dxgi.exp" 2>nul
endlocal
