@echo off
rem For the build scripts that write into tools\bin: refuses when FOLDER lies there and tools\bin is a link into another
rem checkout (a git worktree with joined folders), whose programs other sessions' tests run.
rem   call "%~dp0..\ownbin.cmd" "FOLDER" || exit /b 1
setlocal EnableExtensions DisableDelayedExpansion
set "A="
for %%i in ("%~dp0bin") do set "A=%%~ai"
if not defined A exit /b 0
if "%A:l=%"=="%A%" exit /b 0
set "B=%~dp0bin\"
set "D=%~f1\"
setlocal EnableDelayedExpansion
for /f "delims=" %%b in ("!B!") do if /i "!D:%%b=!"=="!D!" exit /b 0
echo refused: tools\bin is a link into another checkout, and this build would replace the programs its tests run. 1>&2
echo   py -3 -I tools\worktree_data.py on     gives this worktree a tools\bin of its own 1>&2
exit /b 1
