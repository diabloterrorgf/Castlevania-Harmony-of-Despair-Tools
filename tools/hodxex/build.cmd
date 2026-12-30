@echo off
rem Build tools\bin\hodxex.exe (XEX2 unpacker for the enemy clone pipeline) with the portable LLVM in toolchain\
rem and the rexglue SDK's libmspack + rijndael sources (external\rexglue-sdk\thirdparty).
setlocal
set ROOT=%~dp0..\..\
call "%~dp0..\ownbin.cmd" "%ROOT%tools\bin" || exit /b 1
call "%ROOT%tools\vsenv.cmd" || exit /b 1
set M=%ROOT%external\rexglue-sdk\thirdparty\libmspack\libmspack\mspack
set C=%ROOT%external\rexglue-sdk\thirdparty\crypto
if not exist "%ROOT%tools\bin" mkdir "%ROOT%tools\bin"
"%ROOT%toolchain\clang+llvm-20.1.8-x86_64-pc-windows-msvc\bin\clang.exe" -O2 -w -D_CRT_SECURE_NO_WARNINGS -I"%M%" -I"%C%" ^
  "%~dp0hodxex.c" "%M%\lzxd.c" "%M%\system.c" "%C%\rijndael-alg-fst.c" -o "%ROOT%tools\bin\hodxex.exe" || exit /b 1
endlocal
