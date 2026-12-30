@echo off
rem Build GameNetworkingSockets and protobuf for Windows: build_gns.py --target windows-x64 (its header has the details).
rem GNS_OUT_DIR / GNS_BUILD_DIR override the install and build folders, as before.
py -3 -I "%~dp0build_gns.py" --target windows-x64 %* || exit /b 1
exit /b 0
