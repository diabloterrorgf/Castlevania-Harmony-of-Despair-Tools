@echo off
rem OpenHoD online (F7): offline tests. Normal priority. No game files needed.
rem   src\online\tests\run_tests.cmd
rem test_mesh: mesh rules over a fake link. test_link_gns: the real GNS library on 127.0.0.1 (UDP ports 47671-47676).
rem Needs GNS built by tools\recompfork\build-gns.cmd in the HoD Tools checkout (GNS_OUT overrides the path).
rem The parts (each "echo ==" line starts one) run side by side: run_parts.py (src\hod\tests) reads them from this file.
rem   --jobs N, --only REGEX, --list, --no-cache; HOD_TESTS_SERIAL=1 runs this file from top to bottom instead.
rem A part that measures time or has short time limits says "rem @alone" (it then runs with nothing beside it, at the end).
rem   "rem @quiet": the runs of other checkouts pause meanwhile, too (for the tightest limits).
rem Every test program has to end its output with a result ("..., 0 failed", "... ok"; end_line.py); "rem @no-result": a part
rem   that only builds.
if "%HOD_TESTS_SERIAL%"=="1" goto serial
python "%~dp0..\..\hod\tests\run_parts.py" "%~f0" %*
exit /b %errorlevel%
:serial
setlocal
set HERE=%~dp0
set REPO=%HERE%..\..\..\
if "%LLVM_BIN%"=="" set LLVM_BIN=%REPO%..\..\..\toolchain\clang+llvm-22.1.8-x86_64-pc-windows-msvc\bin
if "%GNS_OUT%"=="" set GNS_OUT=%REPO%..\gns-out\win-amd64
set VS=C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools
call "%VS%\VC\Auxiliary\Build\vcvars64.bat" >nul || exit /b 1
set OUT=%REPO%out\onlinetests
if not exist "%OUT%" mkdir "%OUT%"
set CL_FLAGS=/nologo /std:c++latest /EHsc /O2 /MD /W3 -Wno-unused-command-line-argument
echo == mesh
"%LLVM_BIN%\clang-cl.exe" %CL_FLAGS% "%HERE%test_mesh.cpp" "%HERE%..\mesh\mesh.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_mesh.exe" || exit /b 1
"%OUT%\test_mesh.exe" || exit /b 1
echo == link gns (loopback)
rem @quiet
"%LLVM_BIN%\clang-cl.exe" %CL_FLAGS% /DSTEAMNETWORKINGSOCKETS_STATIC_LINK /I "%GNS_OUT%\include\GameNetworkingSockets" ^
  "%HERE%test_link_gns.cpp" "%HERE%..\mesh\mesh.cpp" "%HERE%..\link\link_gns.cpp" "%HERE%..\link\link_dual.cpp" "%HERE%..\game\launch.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_link_gns.exe" ^
  /link "%GNS_OUT%\lib\GameNetworkingSockets_s.lib" "%GNS_OUT%\lib\protobuf.lib" ws2_32.lib iphlpapi.lib bcrypt.lib winmm.lib crypt32.lib || exit /b 1
"%OUT%\test_link_gns.exe" || exit /b 1
echo == two systems (both here; HoD Tools' test_online_two_systems.py: this PC and Linux)
"%LLVM_BIN%\clang-cl.exe" %CL_FLAGS% /DSTEAMNETWORKINGSOCKETS_STATIC_LINK /I "%GNS_OUT%\include\GameNetworkingSockets" ^
  "%HERE%test_two_systems.cpp" "%HERE%..\mesh\mesh.cpp" "%HERE%..\link\link_gns.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_two_systems.exe" ^
  /link "%GNS_OUT%\lib\GameNetworkingSockets_s.lib" "%GNS_OUT%\lib\protobuf.lib" ws2_32.lib iphlpapi.lib bcrypt.lib winmm.lib crypt32.lib || exit /b 1
"%OUT%\test_two_systems.exe" || exit /b 1
echo == lan address
"%LLVM_BIN%\clang-cl.exe" %CL_FLAGS% "%HERE%test_lan_address.cpp" "%HERE%..\game\upnp.cpp" "%HERE%..\game\portmap.cpp" "%HERE%..\game\gateway.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_lan_address.exe" || exit /b 1
"%OUT%\test_lan_address.exe" || exit /b 1
echo == the router's port: PCP, NAT-PMP and the race with UPnP (a stand-in router on 127.0.0.1; T-recomp-fork-nat-pmp)
rem @alone
"%LLVM_BIN%\clang-cl.exe" %CL_FLAGS% "%HERE%test_portmap.cpp" "%HERE%..\game\upnp.cpp" "%HERE%..\game\portmap.cpp" "%HERE%..\game\gateway.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_portmap.exe" || exit /b 1
"%OUT%\test_portmap.exe" || exit /b 1
echo == vnet (fake link)
"%LLVM_BIN%\clang-cl.exe" %CL_FLAGS% /DSTEAMNETWORKINGSOCKETS_STATIC_LINK /I "%GNS_OUT%\include\GameNetworkingSockets" ^
  "%HERE%test_vnet.cpp" "%HERE%..\game\vnet.cpp" "%HERE%..\game\faults.cpp" "%HERE%..\mesh\mesh.cpp" "%HERE%..\link\link_gns.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_vnet.exe" ^
  /link "%GNS_OUT%\lib\GameNetworkingSockets_s.lib" "%GNS_OUT%\lib\protobuf.lib" ws2_32.lib iphlpapi.lib bcrypt.lib winmm.lib crypt32.lib || exit /b 1
"%OUT%\test_vnet.exe" || exit /b 1
echo == lobby (fake link)
rem @alone
"%LLVM_BIN%\clang-cl.exe" %CL_FLAGS% /DSTEAMNETWORKINGSOCKETS_STATIC_LINK /I "%GNS_OUT%\include\GameNetworkingSockets" ^
  "%HERE%test_lobby.cpp" "%HERE%..\game\lobby.cpp" "%HERE%..\game\vnet.cpp" "%HERE%..\game\faults.cpp" "%HERE%..\mesh\mesh.cpp" "%HERE%..\link\link_gns.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_lobby.exe" ^
  /link "%GNS_OUT%\lib\GameNetworkingSockets_s.lib" "%GNS_OUT%\lib\protobuf.lib" ws2_32.lib iphlpapi.lib bcrypt.lib winmm.lib crypt32.lib || exit /b 1
"%OUT%\test_lobby.exe" || exit /b 1
echo == test faults (R1 H9)
"%LLVM_BIN%\clang-cl.exe" %CL_FLAGS% "%HERE%test_faults.cpp" "%HERE%..\game\faults.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_faults.exe" || exit /b 1
"%OUT%\test_faults.exe" || exit /b 1
echo == side channel (R1 H1, H4, H5; fake link)
rem @alone
"%LLVM_BIN%\clang-cl.exe" %CL_FLAGS% /DSTEAMNETWORKINGSOCKETS_STATIC_LINK /I "%GNS_OUT%\include\GameNetworkingSockets" ^
  "%HERE%test_side.cpp" "%HERE%..\game\room.cpp" "%HERE%..\game\members_map.cpp" "%HERE%..\game\side.cpp" "%HERE%..\game\vnet.cpp" "%HERE%..\game\faults.cpp" "%HERE%..\mesh\mesh.cpp" "%HERE%..\link\link_gns.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_side.exe" ^
  /link "%GNS_OUT%\lib\GameNetworkingSockets_s.lib" "%GNS_OUT%\lib\protobuf.lib" ws2_32.lib iphlpapi.lib bcrypt.lib winmm.lib crypt32.lib || exit /b 1
"%OUT%\test_side.exe" || exit /b 1
echo == member map (R1 H3)
"%LLVM_BIN%\clang-cl.exe" %CL_FLAGS% "%HERE%test_members.cpp" "%HERE%..\game\members_map.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_members.exe" || exit /b 1
"%OUT%\test_members.exe" || exit /b 1
echo == net frame clock (R1 H2)
"%LLVM_BIN%\clang-cl.exe" %CL_FLAGS% "%HERE%test_netframe.cpp" "%HERE%..\game\netframe.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_netframe.exe" || exit /b 1
"%OUT%\test_netframe.exe" || exit /b 1
echo == reliable game types (R1 H6)
"%LLVM_BIN%\clang-cl.exe" %CL_FLAGS% "%HERE%test_reltypes.cpp" "%HERE%..\game\reltypes.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_reltypes.exe" || exit /b 1
"%OUT%\test_reltypes.exe" || exit /b 1
echo == chapters by UUID (T-recomp-fork-uuid-online)
"%LLVM_BIN%\clang-cl.exe" %CL_FLAGS% "%HERE%test_chsync.cpp" "%HERE%..\game\chsync.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_chsync.exe" || exit /b 1
"%OUT%\test_chsync.exe" || exit /b 1
echo == characters and items by UUID (T-recomp-fork-uuid-char-online, -uuid-item-online)
"%LLVM_BIN%\clang-cl.exe" %CL_FLAGS% "%HERE%test_idsync.cpp" "%HERE%..\game\idsync.cpp" "%HERE%..\..\hod\items\items.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_idsync.exe" || exit /b 1
"%OUT%\test_idsync.exe" || exit /b 1
echo == script mods by UUID (T-recomp-fork-mod-script-values step 6)
rem @alone
"%LLVM_BIN%\clang-cl.exe" %CL_FLAGS% "%HERE%test_modsync.cpp" "%HERE%..\game\modsync.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_modsync.exe" || exit /b 1
"%OUT%\test_modsync.exe" || exit /b 1
echo == a mod's messages of any size: two players, a slow link, damaged packets (T-recomp-fork-nolimit-net-values)
"%LLVM_BIN%\clang-cl.exe" %CL_FLAGS% "%HERE%test_modmsg.cpp" "%HERE%..\game\modmsg.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_modmsg.exe" || exit /b 1
"%OUT%\test_modmsg.exe" || exit /b 1
echo == a mod's messages, the game side: members, a slow one, a player not in the stage yet (stub_sdk stands in for the SDK)
"%LLVM_BIN%\clang-cl.exe" %CL_FLAGS% /I "%HERE%stub_sdk" "%HERE%test_modmsg_game.cpp" "%HERE%..\game\modmsg.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_modmsg_game.exe" || exit /b 1
"%OUT%\test_modmsg_game.exe" || exit /b 1
echo == script enemies online: what their owners decide (T-em-script-enemies step 8)
"%LLVM_BIN%\clang-cl.exe" %CL_FLAGS% "%HERE%test_enemywords.cpp" "%HERE%..\game\enemywords.cpp" "%HERE%..\game\modmsg.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_enemywords.exe" || exit /b 1
"%OUT%\test_enemywords.exe" || exit /b 1
echo == blows on the parts of script enemies: sums, rounds, lives, a broken link (T-em-enemy-parts)
"%LLVM_BIN%\clang-cl.exe" %CL_FLAGS% "%HERE%test_enemyblows.cpp" "%HERE%..\game\enemyblows.cpp" "%HERE%..\game\modmsg.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_enemyblows.exe" || exit /b 1
"%OUT%\test_enemyblows.exe" || exit /b 1
echo == custom palettes' colors (T-recomp-fork-palette-online)
"%LLVM_BIN%\clang-cl.exe" %CL_FLAGS% "%HERE%test_palsync.cpp" "%HERE%..\game\palsync.cpp" "%HERE%..\..\hod\chars\palette.cpp" ^
  "%HERE%..\..\hod\ids\uuid.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_palsync.exe" || exit /b 1
"%OUT%\test_palsync.exe" || exit /b 1
echo == a game started again while its old links look alive (B-fork-quick-relaunch-no-tables; stub_sdk stands in for the SDK)
"%LLVM_BIN%\clang-cl.exe" %CL_FLAGS% /DSTEAMNETWORKINGSOCKETS_STATIC_LINK /I "%GNS_OUT%\include\GameNetworkingSockets" /I "%HERE%stub_sdk" ^
  "%HERE%test_rejoin.cpp" "%HERE%..\game\chsync.cpp" "%HERE%..\game\modsync.cpp" "%HERE%..\..\hod\texts.cpp" "%HERE%..\game\members_map.cpp" "%HERE%..\game\side.cpp" ^
  "%HERE%..\game\vnet.cpp" "%HERE%..\game\faults.cpp" "%HERE%..\mesh\mesh.cpp" "%HERE%..\link\link_gns.cpp" ^
  "%HERE%..\..\hod\ids\registry.cpp" "%HERE%..\..\hod\ids\uuid.cpp" "%HERE%..\..\hod\ids\json_min.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_rejoin.exe" ^
  /link "%GNS_OUT%\lib\GameNetworkingSockets_s.lib" "%GNS_OUT%\lib\protobuf.lib" ws2_32.lib iphlpapi.lib bcrypt.lib winmm.lib crypt32.lib || exit /b 1
"%OUT%\test_rejoin.exe" || exit /b 1
echo == desync fingerprint (R1 step 1)
"%LLVM_BIN%\clang-cl.exe" %CL_FLAGS% "%HERE%test_desync.cpp" "%HERE%..\game\desync.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_desync.exe" || exit /b 1
"%OUT%\test_desync.exe" || exit /b 1
echo == guard (R1 step 2)
"%LLVM_BIN%\clang-cl.exe" %CL_FLAGS% "%HERE%test_guard.cpp" "%HERE%..\game\guard.cpp" "%HERE%..\game\reltypes.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_guard.exe" || exit /b 1
"%OUT%\test_guard.exe" || exit /b 1
echo == grabbed and thrown enemies (T-recomp-fork-enemy-grab step 4)
"%LLVM_BIN%\clang-cl.exe" %CL_FLAGS% "%HERE%test_grabsync.cpp" "%HERE%..\game\grabsync.cpp" "%HERE%..\game\owners.cpp" ^
  "%HERE%..\..\hod\grab\grab.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_grabsync.exe" || exit /b 1
"%OUT%\test_grabsync.exe" || exit /b 1
echo == one enemy count for every PC (T-recomp-fork-enemy-list-past-500)
"%LLVM_BIN%\clang-cl.exe" %CL_FLAGS% "%HERE%test_countsync.cpp" "%HERE%..\game\countsync.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_countsync.exe" || exit /b 1
"%OUT%\test_countsync.exe" || exit /b 1
echo == a cleared chapter leads the whole room into another: the messages, the host's and a guest's steps
"%LLVM_BIN%\clang-cl.exe" %CL_FLAGS% "%HERE%test_chain.cpp" "%HERE%..\game\chain.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_chain.exe" || exit /b 1
"%OUT%\test_chain.exe" || exit /b 1
echo == a guest's wait for the stage's seed has an end (B-fork-online-guest-waits-seed)
"%LLVM_BIN%\clang-cl.exe" %CL_FLAGS% "%HERE%test_seedwait.cpp" "%HERE%..\game\seedwait.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_seedwait.exe" || exit /b 1
"%OUT%\test_seedwait.exe" || exit /b 1
echo == limits on what another PC sends (netlimits.h)
"%LLVM_BIN%\clang-cl.exe" %CL_FLAGS% "%HERE%test_netlimits.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_netlimits.exe" || exit /b 1
"%OUT%\test_netlimits.exe" || exit /b 1
echo == which boss an order is for (B-fork-boss-orders-mixed-up)
"%LLVM_BIN%\clang-cl.exe" %CL_FLAGS% "%HERE%test_bossorders.cpp" "%HERE%..\game\bossorders.cpp" "%HERE%..\game\hostctx.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_bossorders.exe" || exit /b 1
"%OUT%\test_bossorders.exe" || exit /b 1
echo == owners (R1 step 4b part 1)
"%LLVM_BIN%\clang-cl.exe" %CL_FLAGS% "%HERE%test_owners.cpp" "%HERE%..\game\owners.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_owners.exe" || exit /b 1
"%OUT%\test_owners.exe" || exit /b 1
echo == a stage's messages where the game takes them: desync_game.cpp's stage hooks (stub_sdk stands in for the SDK)
"%LLVM_BIN%\clang-cl.exe" %CL_FLAGS% /D_CRT_SECURE_NO_WARNINGS /DSTEAMNETWORKINGSOCKETS_STATIC_LINK /I "%GNS_OUT%\include\GameNetworkingSockets" /I "%HERE%stub_sdk" ^
  "%HERE%test_stage.cpp" "%HERE%..\..\hod\chars\notinstalled.cpp" "%HERE%..\game\room.cpp" "%HERE%..\game\members_map.cpp" "%HERE%..\game\owners.cpp" "%HERE%..\game\desync.cpp" ^
  "%HERE%..\game\est.cpp" "%HERE%..\game\guard.cpp" "%HERE%..\game\hostctx.cpp" "%HERE%..\game\bossorders.cpp" "%HERE%..\game\netframe.cpp" "%HERE%..\game\faults.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_stage.exe" || exit /b 1
"%OUT%\test_stage.exe" || exit /b 1
echo == prediction goes by the room: pred_game.cpp itself (stub_sdk stands in for the SDK)
"%LLVM_BIN%\clang-cl.exe" %CL_FLAGS% /D_CRT_SECURE_NO_WARNINGS /I "%HERE%stub_sdk" "%HERE%test_pred_room.cpp" "%HERE%..\game\pred.cpp" "%HERE%..\game\measure.cpp" ^
  "%HERE%..\game\room.cpp" "%HERE%..\game\members_map.cpp" "%HERE%..\game\netframe.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_pred_room.exe" || exit /b 1
"%OUT%\test_pred_room.exe" || exit /b 1
echo == est (R1 step 4b part 2)
"%LLVM_BIN%\clang-cl.exe" %CL_FLAGS% "%HERE%test_est.cpp" "%HERE%..\game\est.cpp" "%HERE%..\game\owners.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_est.exe" || exit /b 1
"%OUT%\test_est.exe" || exit /b 1
echo == pred (R1 step 6: prediction block, measurements, predictor)
"%LLVM_BIN%\clang-cl.exe" %CL_FLAGS% "%HERE%test_pred.cpp" "%HERE%..\game\pred.cpp" "%HERE%..\game\measure.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_pred.exe" || exit /b 1
"%OUT%\test_pred.exe" || exit /b 1
echo == hostctx (R1 step 4c part 1)
"%LLVM_BIN%\clang-cl.exe" %CL_FLAGS% "%HERE%test_hostctx.cpp" "%HERE%..\game\hostctx.cpp" "%HERE%..\game\owners.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_hostctx.exe" || exit /b 1
"%OUT%\test_hostctx.exe" || exit /b 1
echo == room codes (T-recomp-fork-relay)
"%LLVM_BIN%\clang-cl.exe" %CL_FLAGS% "%HERE%test_code.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_code.exe" || exit /b 1
"%OUT%\test_code.exe" || exit /b 1
echo == the room server's messages at each limit and past it
"%LLVM_BIN%\clang-cl.exe" %CL_FLAGS% "%HERE%test_message.cpp" "%HERE%..\room\message.cpp" "%HERE%..\..\hod\ids\json_min.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_message.exe" || exit /b 1
"%OUT%\test_message.exe" || exit /b 1
echo == a code room: server, key, sealed messages (T-recomp-fork-relay; a server in memory)
"%LLVM_BIN%\clang-cl.exe" %CL_FLAGS% "%HERE%test_room.cpp" "%HERE%..\room\client.cpp" "%HERE%..\room\message.cpp" "%HERE%..\room\door.cpp" "%HERE%..\..\hod\ids\json_min.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_room.exe" || exit /b 1
"%OUT%\test_room.exe" || exit /b 1
echo == the room's encryption against another program's answers (Monocypher; sealing_vectors.json is HoD Tools' tools\roomserver\sealing_vectors.json)
"%LLVM_BIN%\clang-cl.exe" %CL_FLAGS% "%HERE%test_seal.cpp" "%HERE%..\room\seal_monocypher.cpp" "%HERE%..\room\monocypher\monocypher.c" "%HERE%..\room\client.cpp" "%HERE%..\room\message.cpp" "%HERE%..\room\door.cpp" ^
  "%HERE%..\..\hod\ids\json_min.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_seal.exe" || exit /b 1
"%OUT%\test_seal.exe" "%HERE%sealing_vectors.json" || exit /b 1
echo == the line to the room server (WinHTTP; 127.0.0.1 only)
"%LLVM_BIN%\clang-cl.exe" %CL_FLAGS% "%HERE%test_ws.cpp" "%HERE%..\room\ws_winhttp.cpp" "%HERE%..\room\ws_other.cpp" "%HERE%..\room\client.cpp" "%HERE%..\room\message.cpp" "%HERE%..\room\door.cpp" "%HERE%..\..\hod\ids\json_min.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_ws.exe" /link ws2_32.lib winhttp.lib || exit /b 1
"%OUT%\test_ws.exe" || exit /b 1
echo == a start in a code room: session, vnet and mesh (server and link in memory; stub_sdk stands in for the SDK)
rem @alone
"%LLVM_BIN%\clang-cl.exe" %CL_FLAGS% /DSTEAMNETWORKINGSOCKETS_STATIC_LINK /I "%GNS_OUT%\include\GameNetworkingSockets" /I "%HERE%stub_sdk" ^
  "%HERE%test_code_session.cpp" "%HERE%..\..\hod\texts.cpp" "%HERE%..\game\code_session.cpp" "%HERE%..\game\vnet.cpp" "%HERE%..\game\faults.cpp" "%HERE%..\mesh\mesh.cpp" "%HERE%..\link\link_gns.cpp" ^
  "%HERE%..\room\ws_winhttp.cpp" "%HERE%..\room\ws_other.cpp" "%HERE%..\room\client.cpp" "%HERE%..\room\message.cpp" "%HERE%..\room\door.cpp" "%HERE%..\..\hod\ids\json_min.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_code_session.exe" ^
  /link "%GNS_OUT%\lib\GameNetworkingSockets_s.lib" "%GNS_OUT%\lib\protobuf.lib" ws2_32.lib iphlpapi.lib bcrypt.lib winmm.lib crypt32.lib winhttp.lib || exit /b 1
"%OUT%\test_code_session.exe" || exit /b 1
echo == launch options (F7.4)
"%LLVM_BIN%\clang-cl.exe" %CL_FLAGS% "%HERE%test_launch.cpp" "%HERE%..\game\launch.cpp" "%HERE%..\mesh\mesh.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_launch.exe" || exit /b 1
"%OUT%\test_launch.exe" || exit /b 1
echo == what a log line may say about a player
"%LLVM_BIN%\clang-cl.exe" %CL_FLAGS% "%HERE%test_privacy.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_privacy.exe" || exit /b 1
"%OUT%\test_privacy.exe" || exit /b 1
echo == log lines: each one of the online code goes through privacy.h (check_logs.py)
python "%HERE%check_logs.py" || exit /b 1
echo == link log lines
"%LLVM_BIN%\clang-cl.exe" %CL_FLAGS% "%HERE%test_linklog.cpp" "%HERE%..\game\linklog.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_linklog.exe" || exit /b 1
"%OUT%\test_linklog.exe" || exit /b 1
echo == a title started again in this process (Exit Game, Restart; stub_sdk stands in for the SDK)
"%LLVM_BIN%\clang-cl.exe" %CL_FLAGS% /I "%HERE%stub_sdk" "%HERE%test_startup.cpp" "%HERE%..\game\portmap.cpp" "%HERE%..\game\gateway.cpp" "%HERE%..\..\hod\texts.cpp" "%HERE%..\game\launch.cpp" "%HERE%..\game\linklog.cpp" "%HERE%..\mesh\mesh.cpp" ^
  "%HERE%..\..\hod\platform\localstream.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_startup.exe" || exit /b 1
"%OUT%\test_startup.exe" || exit /b 1
echo == Mod Loader pipe (F7.4)
rem @alone
"%LLVM_BIN%\clang-cl.exe" %CL_FLAGS% "%HERE%test_pipe.cpp" "%HERE%..\game\pipe.cpp" "%HERE%..\..\hod\platform\localstream.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_pipe.exe" || exit /b 1
"%OUT%\test_pipe.exe" || exit /b 1
echo == Discord presence and join (T-recomp-fork-discord-presence; a fake Discord on the test's own pipe)
rem @alone
"%LLVM_BIN%\clang-cl.exe" %CL_FLAGS% "%HERE%test_discord.cpp" "%HERE%..\discord\discord_rpc.cpp" "%HERE%..\discord\discord_client.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_discord.exe" /link shell32.lib || exit /b 1
"%OUT%\test_discord.exe" || exit /b 1
echo == Discord's "in a stage" after a title start: discord_game.cpp itself (stub_sdk stands in for the SDK)
"%LLVM_BIN%\clang-cl.exe" %CL_FLAGS% /I "%HERE%stub_sdk" "%HERE%test_discord_game.cpp" "%HERE%..\discord\discord_rpc.cpp" "%HERE%..\..\hod\texts.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_discord_game.exe" /link shell32.lib user32.lib || exit /b 1
"%OUT%\test_discord_game.exe" || exit /b 1
echo == game sockets (a new member's frames reach the game at once; stub_sdk stands in for the SDK)
"%LLVM_BIN%\clang-cl.exe" %CL_FLAGS% /I "%HERE%stub_sdk" "%HERE%test_gamesock.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_gamesock.exe" || exit /b 1
"%OUT%\test_gamesock.exe" || exit /b 1
echo == helper threads and the game's memory: a cancelled search, a title that ends (stub_sdk stands in for the SDK)
"%LLVM_BIN%\clang-cl.exe" %CL_FLAGS% /I "%HERE%stub_sdk" "%HERE%test_guestjobs.cpp" "%HERE%..\game\members_map.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_guestjobs.exe" || exit /b 1
"%OUT%\test_guestjobs.exe" || exit /b 1
echo == starting and leaving (a Leave while online starts; fake parts)
"%LLVM_BIN%\clang-cl.exe" %CL_FLAGS% /I "%HERE%stub_sdk" "%HERE%test_leave_start.cpp" "%HERE%..\game\portmap.cpp" "%HERE%..\game\gateway.cpp" "%HERE%..\..\hod\texts.cpp" "%HERE%..\game\launch.cpp" "%HERE%..\game\linklog.cpp" "%HERE%..\game\faults.cpp" ^
  "%HERE%..\mesh\mesh.cpp" "%HERE%..\..\hod\platform\localstream.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_leave_start.exe" || exit /b 1
"%OUT%\test_leave_start.exe" || exit /b 1
echo == Mod Loader control messages (F7.5; fake link)
"%LLVM_BIN%\clang-cl.exe" %CL_FLAGS% /DSTEAMNETWORKINGSOCKETS_STATIC_LINK /I "%GNS_OUT%\include\GameNetworkingSockets" ^
  "%HERE%test_ctl.cpp" "%HERE%..\game\ctl.cpp" "%HERE%..\game\vnet.cpp" "%HERE%..\game\faults.cpp" "%HERE%..\mesh\mesh.cpp" "%HERE%..\link\link_gns.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_ctl.exe" ^
  /link "%GNS_OUT%\lib\GameNetworkingSockets_s.lib" "%GNS_OUT%\lib\protobuf.lib" ws2_32.lib iphlpapi.lib bcrypt.lib winmm.lib crypt32.lib || exit /b 1
"%OUT%\test_ctl.exe" || exit /b 1
echo == steam relay only (a stand-in for Steam)
rem (Linux: its own lines, src\tests\linux_tests.txt)
if "%OS%"=="Windows_NT" (
  "%LLVM_BIN%\clang-cl.exe" %CL_FLAGS% /LD /DSTEAMNETWORKINGSOCKETS_STATIC_LINK /I "%GNS_OUT%\include\GameNetworkingSockets" ^
    "%HERE%fake_steam_api.cpp" /Fo"%OUT%\\" /Fe"%OUT%\fake_steam_api.dll" || exit /b 1
  "%LLVM_BIN%\clang-cl.exe" %CL_FLAGS% /DSTEAMNETWORKINGSOCKETS_STATIC_LINK /I "%GNS_OUT%\include\GameNetworkingSockets" ^
    "%HERE%test_steam_relay.cpp" "%HERE%..\link\steam\link_steam.cpp" ^
    /Fo"%OUT%\\" /Fe"%OUT%\test_steam_relay.exe" || exit /b 1
  "%OUT%\test_steam_relay.exe" "%OUT%\fake_steam_api.dll" || exit /b 1
)
echo == who a steam host lets in, what a player shows of the room (the same stand-in, beside the program)
if "%OS%"=="Windows_NT" (
  if not exist "%OUT%\steam_session" mkdir "%OUT%\steam_session"
  "%LLVM_BIN%\clang-cl.exe" %CL_FLAGS% /LD /DSTEAMNETWORKINGSOCKETS_STATIC_LINK /I "%GNS_OUT%\include\GameNetworkingSockets" ^
    "%HERE%fake_steam_api.cpp" /Fo"%OUT%\steam_session\\" /Fe"%OUT%\steam_session\steam_api64.dll" || exit /b 1
  "%LLVM_BIN%\clang-cl.exe" %CL_FLAGS% /DSTEAMNETWORKINGSOCKETS_STATIC_LINK /I "%HERE%stub_sdk" /I "%GNS_OUT%\include\GameNetworkingSockets" ^
    "%HERE%test_steam_session.cpp" "%HERE%..\game\steam_session.cpp" "%HERE%..\link\steam\link_steam.cpp" "%HERE%..\link\link_dual.cpp" ^
    "%HERE%..\..\hod\texts.cpp" /Fo"%OUT%\steam_session\\" /Fe"%OUT%\steam_session\test_steam_session.exe" || exit /b 1
  "%OUT%\steam_session\test_steam_session.exe" || exit /b 1
)
echo == link steam (build only; set HOD_STEAM_SMOKE=1 to run the one-account smoke test, needs Steam signed in)
rem @no-result
"%LLVM_BIN%\clang-cl.exe" %CL_FLAGS% /DSTEAMNETWORKINGSOCKETS_STATIC_LINK /I "%GNS_OUT%\include\GameNetworkingSockets" ^
  "%HERE%test_link_steam.cpp" "%HERE%..\link\steam\link_steam.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_link_steam.exe" || exit /b 1
if "%HOD_STEAM_SMOKE%"=="1" (
  call "%HERE%run_steam_smoke.cmd" || exit /b 1
)
echo ONLINE TESTS OK
exit /b 0
