@echo off
rem Builds the game bridge and proof tests (out\test_bh_game.exe) against the Lua and wasm3 objects of build_lua.cmd
rem and build_wasm.cmd (run those first). Run the test from tools\hodproxy\tests\harness.
setlocal
set ROOT=%~dp0..\..\..\..\
call "%ROOT%tools\vsenv.cmd" || exit /b 1
if not exist "%~dp0out" mkdir "%~dp0out"
set LLVM=%ROOT%toolchain\clang+llvm-20.1.8-x86_64-pc-windows-msvc\bin
set /p W3FLAGS=<"%ROOT%tools\hodproxy\behaviour\vendor\flags.txt"
"%LLVM%\clang.exe" --target=wasm32 -mcpu=mvp -O2 -nostdlib -fno-builtin -Wl,--no-entry -Wl,--allow-undefined ^
  -Wl,--initial-memory=131072 -Wl,--max-memory=16777216 "%ROOT%tools\hodproxy\behaviour\proof\proof-refectio-wasm\main.c" ^
  -o "%~dp0out\proof-refectio-wasm.wasm" || exit /b 1
"%LLVM%\clang.exe" --target=wasm32 -mcpu=mvp -O2 -nostdlib -fno-builtin -Wl,--no-entry -Wl,--allow-undefined ^
  -Wl,--initial-memory=131072 -Wl,--max-memory=16777216 "%~dp0wasm_test\bodyart.c" -o "%~dp0out\bodyart.wasm" || exit /b 1
"%LLVM%\clang.exe" --target=wasm32 -mcpu=mvp -O2 -nostdlib -fno-builtin -Wl,--no-entry -Wl,--allow-undefined ^
  -Wl,--initial-memory=131072 -Wl,--max-memory=16777216 "%~dp0wasm_test\boxes.c" -o "%~dp0out\boxes.wasm" || exit /b 1
"%LLVM%\clang.exe" --target=wasm32 -mcpu=mvp -O2 -nostdlib -fno-builtin -Wl,--no-entry -Wl,--allow-undefined ^
  -Wl,--initial-memory=131072 -Wl,--max-memory=16777216 "%~dp0wasm_test\mastery.c" -o "%~dp0out\mastery.wasm" || exit /b 1
"%LLVM%\clang.exe" --target=wasm32 -mcpu=mvp -O2 -nostdlib -fno-builtin -Wl,--no-entry -Wl,--allow-undefined ^
  -Wl,--initial-memory=131072 -Wl,--max-memory=16777216 "%~dp0wasm_test\enemyw.c" -o "%~dp0out\enemyw.wasm" || exit /b 1
"%LLVM%\clang.exe" --target=wasm32 -mcpu=mvp -O2 -nostdlib -fno-builtin -Wl,--no-entry -Wl,--allow-undefined ^
  -Wl,--initial-memory=131072 -Wl,--max-memory=16777216 "%~dp0wasm_test\skills.c" -o "%~dp0out\skills.wasm" || exit /b 1
"%LLVM%\clang.exe" --target=wasm32 -mcpu=mvp -O2 -nostdlib -fno-builtin -Wl,--no-entry -Wl,--allow-undefined ^
  -Wl,--initial-memory=131072 -Wl,--max-memory=16777216 "%~dp0wasm_test\addstatus.c" -o "%~dp0out\addstatus.wasm" || exit /b 1
"%LLVM%\clang.exe" --target=wasm32 -mcpu=mvp -O2 -nostdlib -fno-builtin -Wl,--no-entry -Wl,--allow-undefined ^
  -Wl,--initial-memory=131072 -Wl,--max-memory=16777216 "%~dp0wasm_test\equip.c" -o "%~dp0out\equip.wasm" || exit /b 1
"%LLVM%\clang.exe" --target=wasm32 -mcpu=mvp -O2 -nostdlib -fno-builtin -Wl,--no-entry -Wl,--allow-undefined ^
  -Wl,--initial-memory=131072 -Wl,--max-memory=16777216 "%~dp0wasm_test\grant.c" -o "%~dp0out\grant.wasm" || exit /b 1
"%LLVM%\clang.exe" --target=wasm32 -mcpu=mvp -O2 -nostdlib -fno-builtin -Wl,--no-entry -Wl,--allow-undefined ^
  -Wl,--initial-memory=131072 -Wl,--max-memory=16777216 "%~dp0wasm_test\menutext.c" -o "%~dp0out\menutext.wasm" || exit /b 1
"%LLVM%\clang.exe" --target=wasm32 -mcpu=mvp -O2 -nostdlib -fno-builtin -Wl,--no-entry -Wl,--allow-undefined ^
  -Wl,--initial-memory=131072 -Wl,--max-memory=16777216 "%~dp0wasm_test\anchor.c" -o "%~dp0out\anchor.wasm" || exit /b 1
"%LLVM%\clang.exe" --target=wasm32 -mcpu=mvp -O2 -nostdlib -fno-builtin -Wl,--no-entry -Wl,--allow-undefined ^
  -Wl,--initial-memory=131072 -Wl,--max-memory=16777216 "%~dp0wasm_test\menuitems.c" -o "%~dp0out\menuitems.wasm" || exit /b 1
"%LLVM%\clang.exe" --target=wasm32 -mcpu=mvp -O2 -nostdlib -fno-builtin -Wl,--no-entry -Wl,--allow-undefined ^
  -Wl,--initial-memory=131072 -Wl,--max-memory=16777216 "%~dp0wasm_test\itemname.c" -o "%~dp0out\itemname.wasm" || exit /b 1
"%LLVM%\clang.exe" --target=wasm32 -mcpu=mvp -O2 -nostdlib -fno-builtin -Wl,--no-entry -Wl,--allow-undefined ^
  -Wl,--initial-memory=131072 -Wl,--max-memory=16777216 "%~dp0wasm_test\hurtbox.c" -o "%~dp0out\hurtbox.wasm" || exit /b 1
"%LLVM%\clang.exe" --target=wasm32 -mcpu=mvp -O2 -nostdlib -fno-builtin -Wl,--no-entry -Wl,--allow-undefined ^
  -Wl,--initial-memory=131072 -Wl,--max-memory=16777216 "%~dp0wasm_test\hurtbox_touch.c" -o "%~dp0out\hurtbox_touch.wasm" || exit /b 1
"%LLVM%\clang.exe" --target=wasm32 -mcpu=mvp -O2 -nostdlib -fno-builtin -Wl,--no-entry -Wl,--allow-undefined ^
  -Wl,--initial-memory=131072 -Wl,--max-memory=16777216 "%~dp0wasm_test\smallcalls.c" -o "%~dp0out\smallcalls.wasm" || exit /b 1
"%LLVM%\clang.exe" --target=wasm32 -mcpu=mvp -O2 -nostdlib -fno-builtin -Wl,--no-entry -Wl,--allow-undefined ^
  -Wl,--initial-memory=131072 -Wl,--max-memory=16777216 "%~dp0wasm_test\menudraw.c" -o "%~dp0out\menudraw.wasm" || exit /b 1
"%LLVM%\clang.exe" --target=wasm32 -mcpu=mvp -O2 -nostdlib -fno-builtin -Wl,--no-entry -Wl,--allow-undefined ^
  -Wl,--initial-memory=131072 -Wl,--max-memory=16777216 "%~dp0wasm_test\menuvalue.c" -o "%~dp0out\menuvalue.wasm" || exit /b 1
"%LLVM%\clang.exe" --target=wasm32 -mcpu=mvp -O2 -nostdlib -fno-builtin -Wl,--no-entry -Wl,--allow-undefined ^
  -Wl,--initial-memory=131072 -Wl,--max-memory=16777216 "%~dp0wasm_test\solid.c" -o "%~dp0out\solid.wasm" || exit /b 1
rem texture.wasm for test_bh_game_draw.inc's test_texture (spec v0.52 assets.textures). Skipped while the file is missing.
if exist "%~dp0wasm_test\texture.c" (
  "%LLVM%\clang.exe" --target=wasm32 -mcpu=mvp -O2 -nostdlib -fno-builtin -Wl,--no-entry -Wl,--allow-undefined -Wl,--initial-memory=131072 -Wl,--max-memory=16777216 "%~dp0wasm_test\texture.c" -o "%~dp0out\texture.wasm" || exit /b 1
)
"%LLVM%\clang++.exe" -O1 -std=c++20 -fuse-ld=lld -Wall -Wno-unused-function %W3FLAGS% -D_CRT_SECURE_NO_WARNINGS ^
  "%~dp0test_bh_game.cpp" "%~dp0out\lua\*.o" "%~dp0out\wasm3\*.o" -o "%~dp0out\test_bh_game.exe" -lkernel32 || exit /b 1
del "%~dp0out\*.lib" "%~dp0out\*.exp" 2>nul
endlocal
