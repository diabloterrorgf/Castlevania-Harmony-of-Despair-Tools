@echo off
rem Builds bench-wasm\main.wasm (the toolchain clang, as tools\hodproxy\tests\harness\build_game.cmd does for the refectio proof).
setlocal
set ROOT=%~dp0..\..\..\..\..\
set LLVM=%ROOT%toolchain\clang+llvm-20.1.8-x86_64-pc-windows-msvc\bin
"%LLVM%\clang.exe" --target=wasm32 -mcpu=mvp -O2 -nostdlib -fno-builtin -Wl,--no-entry -Wl,--allow-undefined ^
  -Wl,--initial-memory=131072 -Wl,--max-memory=16777216 "%~dp0bench-wasm\main.c" -o "%~dp0bench-wasm\main.wasm"
endlocal & exit /b %ERRORLEVEL%
