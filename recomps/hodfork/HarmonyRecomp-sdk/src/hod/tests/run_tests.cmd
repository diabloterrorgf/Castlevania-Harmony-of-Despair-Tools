@echo off
rem OpenHoD mod host: offline tests (no game files needed). Normal priority.
rem   src\hod\tests\run_tests.cmd [SDK_DIR]
rem SDK_DIR: the installed ReXGlue v0.14 SDK (default: ..\sdk-gfx\win-amd64 beside the repo, as in the HoD Map Editor's
rem recomps\hodfork, written by tools\recompfork\build-sdk.cmd). Uses the same clang as the game build (Clang 22);
rem LLVM_BIN overrides where it is.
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
set SDK=%~1
if "%SDK%"=="" set SDK=%REPO%..\sdk-gfx\win-amd64
if "%LLVM_BIN%"=="" set LLVM_BIN=%REPO%..\..\..\toolchain\clang+llvm-22.1.8-x86_64-pc-windows-msvc\bin
set VS=C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools
call "%VS%\VC\Auxiliary\Build\vcvars64.bat" >nul || exit /b 1
set OUT=%REPO%out\hodtests
if not exist "%OUT%" mkdir "%OUT%"
set CXX="%LLVM_BIN%\clang-cl.exe" /nologo /std:c++latest /EHsc /O2 /MD /W3 -Wno-unused-command-line-argument ^
  /DNOMINMAX /DWIN32_LEAN_AND_MEAN /DREX_PHYSICAL_OFFSET_IN_CODE=0 /DTRACY_IMPORTS /DTRACY_ENABLE /DTRACY_ON_DEMAND ^
  /DTRACY_DELAYED_INIT /DTRACY_MANUAL_LIFETIME /DTRACY_FIBERS /I "%SDK%\include" /I "%HERE%.."
echo == generator
python "%HERE%..\gen_hooks.py" --check || exit /b 1
python "%HERE%test_gen_hooks.py" || exit /b 1
python "%HERE%test_gen_write.py" || exit /b 1
echo == the public source: the game's lines out of a tree and back again (scripts/game_copies.py)
python "%HERE%test_game_copies.py" || exit /b 1
echo == time limits on a busy PC (busy_pc.h: measured again only when the PC was busy, a real slowdown fails)
%CXX% "%HERE%test_busy_pc.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_busy_pc.exe" || exit /b 1
"%OUT%\test_busy_pc.exe" || exit /b 1
echo == the runner of these parts and its kept objects (run_parts.py, cxx_cache.py)
python "%HERE%test_run_parts.py" || exit /b 1
echo == platform layer: no Windows call outside src/hod/platform or a platform #if, and the layer itself
python "%HERE%check_windows_calls.py" --selftest || exit /b 1
%CXX% "%HERE%test_platform.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_platform.exe" /link shell32.lib || exit /b 1
"%OUT%\test_platform.exe" || exit /b 1
echo == the compatibility windows.h's calls (src/hod/platform/wincompat.h), beside the real ones
rem @alone
%CXX% "%HERE%test_wincompat.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_wincompat.exe" || exit /b 1
"%OUT%\test_wincompat.exe" || exit /b 1
echo == local streams: the named pipe and the Unix-domain socket under the game API and the control channel
rem @alone
%CXX% "%HERE%test_localstream.cpp" "%HERE%..\platform\localstream.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_localstream.exe" || exit /b 1
"%OUT%\test_localstream.exe" || exit /b 1
echo == software pads: the pad server's lines, taps and flicks between two reads, a server that goes and comes back
rem @alone
%CXX% "%HERE%test_softpad.cpp" "%HERE%..\softpad\feed.cpp" "%HERE%..\platform\localstream.cpp" "%HERE%..\api\json.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_softpad.exe" || exit /b 1
"%OUT%\test_softpad.exe" || exit /b 1
echo == software pads: a normal start has none and no way in for one; a test start reads nothing else
%CXX% "%HERE%test_softpad_start.cpp" "%HERE%..\softpad\driver.cpp" "%HERE%..\softpad\feed.cpp" "%HERE%..\platform\localstream.cpp" "%HERE%..\api\json.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_softpad_start.exe" /link /LIBPATH:"%SDK%\lib" rexbase.lib || exit /b 1
for %%D in (rexbase.dll rexfilesystem.dll TracyClient.dll) do (
  copy /y "%SDK%\bin\%%D" "%OUT%\" >nul || exit /b 1
)
"%OUT%\test_softpad_start.exe" || exit /b 1
echo == touch controls of a phone: a pad beside SDL's, taps kept, nothing held once they are gone; when a stage is played
%CXX% "%HERE%test_touchpad.cpp" "%HERE%..\touchpad\touchpad.cpp" "%HERE%..\..\pad_remap.cpp" "%HERE%..\softpad\feed.cpp" "%HERE%..\platform\localstream.cpp" "%HERE%..\api\json.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_touchpad.exe" /link /LIBPATH:"%SDK%\lib" rexbase.lib || exit /b 1
for %%D in (rexbase.dll rexfilesystem.dll TracyClient.dll) do (
  copy /y "%SDK%\bin\%%D" "%OUT%\" >nul || exit /b 1
)
"%OUT%\test_touchpad.exe" || exit /b 1
echo == the pads' buttons for scripts where there is no XInput (padlook.h)
%CXX% "%HERE%test_padlook.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_padlook.exe" || exit /b 1
"%OUT%\test_padlook.exe" || exit /b 1
echo == the window's keys for scripts on Linux (windowkeys.h)
%CXX% "%HERE%test_windowkeys.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_windowkeys.exe" || exit /b 1
"%OUT%\test_windowkeys.exe" || exit /b 1
echo == mod host
rem @alone
%CXX% "%HERE%test_hod.cpp" "%HERE%..\bus.cpp" "%HERE%..\hooks_gen.cpp" "%HERE%..\inputs.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_hod.exe" || exit /b 1
"%OUT%\test_hod.exe" || exit /b 1
echo == the finished picture as a file
%CXX% "%HERE%test_picture.cpp" "%HERE%..\picture.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_picture.exe" || exit /b 1
"%OUT%\test_picture.exe" "%OUT%\picture" || exit /b 1
python "%HERE%test_picture.py" "%OUT%\picture" || exit /b 1
echo == F3: options, modules.txt, redirect table and tree
%CXX% "%HERE%test_f3.cpp" "%HERE%..\files.cpp" "%HERE%..\modules.cpp" "%HERE%..\slots.cpp" "%HERE%..\options.cpp" "%HERE%..\..\names.cpp" "%HERE%..\inputs.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_f3.exe" || exit /b 1
"%OUT%\test_f3.exe" || exit /b 1
echo == which module a clone slot's line means
%CXX% "%HERE%test_moduleof.cpp" "%HERE%..\moduleof.cpp" "%HERE%..\slots.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_moduleof.exe" || exit /b 1
"%OUT%\test_moduleof.exe" || exit /b 1
echo == F4: clone slots and the clone-class registry
%CXX% "%HERE%test_f4.cpp" "%HERE%..\clones.cpp" "%HERE%..\slots.cpp" "%HERE%..\enemyrec.cpp" "%HERE%..\ids\uuid.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_f4.exe" || exit /b 1
"%OUT%\test_f4.exe" || exit /b 1
echo == F4: boss copies' room values
%CXX% "%HERE%test_bosscopy.cpp" "%HERE%..\bosscopy.cpp" "%HERE%..\clones.cpp" "%HERE%..\enemyrec.cpp" "%HERE%..\ids\uuid.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_bosscopy.exe" || exit /b 1
"%OUT%\test_bosscopy.exe" || exit /b 1
echo == recoloured DLC variants' own sprite names (dlcopd lines; the stand-in's sprite path)
%CXX% "%HERE%test_dlcvar.cpp" "%HERE%..\dlcvar.cpp" "%HERE%..\clones.cpp" "%HERE%..\enemyrec.cpp" "%HERE%..\ids\uuid.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_dlcvar.exe" || exit /b 1
"%OUT%\test_dlcvar.exe" || exit /b 1
echo == enlarged DLC enemy copies turn where a wall stops the body (wallturn lines; the wall probe's answer)
%CXX% "%HERE%test_wallturn.cpp" "%HERE%..\wallturn.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_wallturn.exe" || exit /b 1
"%OUT%\test_wallturn.exe" || exit /b 1
echo == custom enemies run the module of their line, whatever their record is called (runs lines; the path at the load)
%CXX% "%HERE%test_enemyruns.cpp" "%HERE%..\enemyruns.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_enemyruns.exe" || exit /b 1
"%OUT%\test_enemyruns.exe" || exit /b 1
echo == F3: the file layer in the runtime's file system (rexfilesystem.dll, ReXGlue v0.14)
rem (memory crosses into the SDK's libraries: operator new and delete forward to its host allocator, as in the game)
%CXX% "%HERE%test_f3_vfs.cpp" "%HERE%..\files.cpp" "%HERE%..\files_vfs.cpp" ^
  "%SDK%\lib\cmake\rexglue\rexglue_host_alloc_stub.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_f3_vfs.exe" /link "%SDK%\lib\rexbase.lib" || exit /b 1
for %%D in (rexbase.dll rexfilesystem.dll TracyClient.dll) do (
  copy /y "%SDK%\bin\%%D" "%OUT%\" >nul || exit /b 1
)
"%OUT%\test_f3_vfs.exe" || exit /b 1
echo == the save file's disk side in the runtime's file system: a read-only save is replaced
%CXX% "%HERE%test_save_readonly.cpp" "%HERE%..\ports\savefile_game.cpp" ^
  "%SDK%\lib\cmake\rexglue\rexglue_host_alloc_stub.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_save_readonly.exe" /link "%SDK%\lib\rexbase.lib" || exit /b 1
for %%D in (rexbase.dll rexfilesystem.dll TracyClient.dll) do (
  copy /y "%SDK%\bin\%%D" "%OUT%\" >nul || exit /b 1
)
"%OUT%\test_save_readonly.exe" || exit /b 1
echo == the window's title: OpenHoD's version and the SDK's (version_text.h, names.cpp)
%CXX% /I "%HERE%..\.." "%HERE%test_title.cpp" "%HERE%..\..\names.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_title.exe" || exit /b 1
"%OUT%\test_title.exe" "%HERE%..\..\..\version.txt" || exit /b 1
echo == file names outside the Windows code page beside the game (dlc.cpp's own functions)
python "%HERE%cut_text.py" "%HERE%..\..\dlc.cpp" "%OUT%\host_names.inc" "std::string Lower(" "std::set<std::string> HostLibraries()" "std::string LibraryFileOf(" || exit /b 1
%CXX% /I "%OUT%" "%HERE%test_host_names.cpp" "%SDK%\lib\cmake\rexglue\rexglue_host_alloc_stub.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_host_names.exe" /link "%SDK%\lib\rexbase.lib" || exit /b 1
for %%D in (rexbase.dll TracyClient.dll) do (
  copy /y "%SDK%\bin\%%D" "%OUT%\" >nul || exit /b 1
)
"%OUT%\test_host_names.exe" || exit /b 1
echo == pads stop rumbling when the title ends (harmonyrecomp_app.h's own functions)
python "%HERE%cut_text.py" --calls "%HERE%..\..\harmonyrecomp_app.h" "void OnShutdown() override {" "StopRumble();" || exit /b 1
python "%HERE%cut_text.py" "%HERE%..\..\harmonyrecomp_app.h" "%OUT%\rumble_stop.inc" "void OnTitleExit(" "void StopRumble() {" || exit /b 1
%CXX% /I "%OUT%" "%HERE%test_rumble_stop.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_rumble_stop.exe" || exit /b 1
"%OUT%\test_rumble_stop.exe" || exit /b 1
echo == crash log: a child crashes in sub_82001234 (host thread, then a bound guest thread); its report names the
echo    frames from the exe's /MAP map and lists the guest registers (src\crash_log.cpp, src\crash_map.cpp)
%CXX% /I "%HERE%..\.." "%HERE%..\..\tests\test_crash_log.cpp" "%HERE%..\..\crash_log.cpp" "%HERE%..\..\crash_map.cpp" "%HERE%..\..\crash_context.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_crash_log.exe" /link /MAP:"%OUT%\test_crash_log.map" "%SDK%\lib\rexkernel.lib" ^
  "%SDK%\lib\rexbase.lib" || exit /b 1
for %%D in (rexkernel.dll rexppc.dll) do (
  copy /y "%SDK%\bin\%%D" "%OUT%\" >nul || exit /b 1
)
"%OUT%\test_crash_log.exe" > "%OUT%\test_crash_log.txt" || (type "%OUT%\test_crash_log.txt" & exit /b 1)
echo test_crash_log: OK
echo == ids: the identity registry (UUID to engine index)
python "%HERE%..\ids\gen_official.py" --check || exit /b 1
%CXX% "%HERE%test_ids.cpp" "%HERE%..\ids\uuid.cpp" "%HERE%..\ids\json_min.cpp" "%HERE%..\ids\registry.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_ids.exe" || exit /b 1
rem (the shared vectors: the fork keeps a copy; beside the HoD tools their file is checked too)
set VEC="%HERE%uuid_vectors.json"
set HODVEC=%REPO%..\..\..\tools\hodlib\data\uuid_vectors.json
if exist "%HODVEC%" set VEC=%VEC% "%HODVEC%"
"%OUT%\test_ids.exe" %VEC% || exit /b 1
echo == item table of format 2 mods (openhod_items.json, game_characters)
%CXX% "%HERE%test_itemtable.cpp" "%HERE%..\items\itemtable.cpp" "%HERE%..\ids\uuid.cpp" "%HERE%..\ids\json_min.cpp" "%HERE%..\ids\registry.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_itemtable.exe" || exit /b 1
"%OUT%\test_itemtable.exe" "%HERE%itemtable_fixture.json" || exit /b 1
echo == item icons of format 2 mods: own pages and cells, against the game's icon functions
python "%HERE%walks_extract.py" "%OUT%\item_icon_ports.inc" sub_823C9448 sub_82595A68 sub_823E5950 sub_823F36F8 sub_823FBAA0 || exit /b 1
%CXX% /DHOD_PORT_TEST /I "%OUT%" "%HERE%test_icons.cpp" "%HERE%..\items\icons.cpp" "%HERE%..\items\icons_game.cpp" "%HERE%..\items\itemtable.cpp" ^
  "%HERE%..\items\items.cpp" "%HERE%..\ids\uuid.cpp" "%HERE%..\ids\json_min.cpp" "%HERE%..\ids\registry.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_icons.exe" || exit /b 1
"%OUT%\test_icons.exe" || exit /b 1
echo == format 2 mods: chests and drops (rates; the chest list, chest pick and drop roll and soul roll ports against the originals)
python "%HERE%cut_ports.py" "%HERE%..\items\items_walks.cpp" "%OUT%\loot_ports.inc" sub_823A8CD0 sub_823AA6D8 sub_82242F18 sub_82243248 || exit /b 1
%CXX% /DHOD_PORT_TEST /I "%OUT%" "%HERE%test_loot.cpp" "%HERE%..\items\loot.cpp" "%HERE%..\items\loot_game.cpp" ^
  "%HERE%..\items\items.cpp" "%HERE%..\items\items_inv.cpp" "%HERE%..\items\itemtable.cpp" "%HERE%..\ids\uuid.cpp" ^
  "%HERE%..\ids\json_min.cpp" "%HERE%..\ids\registry.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_loot.exe" || exit /b 1
"%OUT%\test_loot.exe" || exit /b 1
echo == generated tree: the checks against generated\ need one, made from this checkout's codegen configs
rem (GENTREE set: the tree exists and is current. A stale tree, older than the configs this checkout has now, would
rem  blame correct committed copies, so those checks are skipped with a warning; B-fork-gen-tree-stale)
set GENTREE=
if exist "%REPO%generated\default\harmonyrecomp_init.cpp" set GENTREE=1
if not defined GENTREE echo no generated tree: the checks against it are skipped
if defined GENTREE (
  python "%HERE%gen_tree_state.py" "%REPO%."
  if errorlevel 11 exit /b 1
  if errorlevel 10 (set "GENTREE=") else if errorlevel 1 exit /b 1
)
echo == ports: the copies of the generated originals are current (needs a current generated tree: skipped without one)
if not defined GENTREE echo skipped: no current generated tree
if defined GENTREE (
  python "%HERE%gen_extract.py" check "%REPO%generated\default" || exit /b 1
  python "%HERE%..\ports\make_ports.py" check "%REPO%generated\default" || exit /b 1
  python "%HERE%..\chars\gen_cankick_ports.py" check "%REPO%generated" || exit /b 1
  python "%HERE%..\chars\gen_mech_ports.py" check "%REPO%generated" || exit /b 1
  python "%HERE%..\chars\gen_shanoa_ports.py" check "%REPO%generated" || exit /b 1
)
echo == enemy records past a package's 10 places: the allocator and the loader's copy-port against the original
%CXX% /DHOD_PORT_TEST "%HERE%test_enemyrec.cpp" "%HERE%..\enemyrec.cpp" "%HERE%..\ports\enemyrec_loader.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_enemyrec.exe" || exit /b 1
"%OUT%\test_enemyrec.exe" || exit /b 1
echo == script enemies: what the body answers beside the official library, and a life driven by the game's own code
%CXX% /DHOD_PORT_TEST "%HERE%test_scriptenemy_slots.cpp" "%HERE%..\scriptenemy\body.cpp" "%HERE%..\scriptenemy\shot.cpp" "%HERE%..\scriptenemy\modshots.cpp" "%HERE%..\scriptenemy\kinds.cpp" ^
  "%HERE%..\ids\registry.cpp" "%HERE%..\ids\uuid.cpp" "%HERE%..\ids\json_min.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_scriptenemy_slots.exe" || exit /b 1
"%OUT%\test_scriptenemy_slots.exe" || exit /b 1
%CXX% /DHOD_PORT_TEST "%HERE%test_scriptenemy_game.cpp" "%HERE%..\ports\standin_make.cpp" "%HERE%..\scriptenemy\dlccopy.cpp" "%HERE%..\scriptenemy\body.cpp" "%HERE%..\scriptenemy\shot.cpp" "%HERE%..\scriptenemy\modshots.cpp" ^
  "%HERE%..\scriptenemy\kinds.cpp" "%HERE%..\ids\registry.cpp" "%HERE%..\ids\uuid.cpp" "%HERE%..\ids\json_min.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_scriptenemy_game.exe" || exit /b 1
"%OUT%\test_scriptenemy_game.exe" || exit /b 1
echo == things: the hint beside a thing that can be picked up, as the game makes a mirror's (things/things.h)
%CXX% /DHOD_PORT_TEST "%HERE%test_things.cpp" "%HERE%..\things\things_game.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_things.exe" || exit /b 1
"%OUT%\test_things.exe" || exit /b 1
echo == script enemies: their own shots beside an official shot library and today's own, and a shot's life in the game's own code
%CXX% /DHOD_PORT_TEST "%HERE%test_scriptenemy_shot.cpp" "%HERE%..\scriptenemy\shot.cpp" "%HERE%..\scriptenemy\modshots.cpp" "%HERE%..\scriptenemy\kinds.cpp" ^
  "%HERE%..\ids\registry.cpp" "%HERE%..\ids\uuid.cpp" "%HERE%..\ids\json_min.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_scriptenemy_shot.exe" || exit /b 1
"%OUT%\test_scriptenemy_shot.exe" "%HERE%enemy_shot_trace.txt" || exit /b 1
python "%HERE%extract_ports.py" "%HERE%..\items\items_walks.cpp" "%OUT%\shotgame_ports.inc" openhod_items_sub_8248DB90 openhod_items_sub_8248E1C8 || exit /b 1
%CXX% /DHOD_PORT_TEST /I "%OUT%" "%HERE%test_scriptenemy_shotgame.cpp" "%HERE%..\scriptenemy\shot.cpp" "%HERE%..\scriptenemy\modshots.cpp" "%HERE%..\scriptenemy\kinds.cpp" ^
  "%HERE%..\items\items_shots.cpp" "%HERE%..\items\items.cpp" "%HERE%..\ids\registry.cpp" "%HERE%..\ids\uuid.cpp" "%HERE%..\ids\json_min.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_scriptenemy_shotgame.exe" || exit /b 1
"%OUT%\test_scriptenemy_shotgame.exe" || exit /b 1
echo == the shots of mods without a library: beside the two official libraries whose behaviour they have
%CXX% /DHOD_PORT_TEST "%HERE%test_modshots.cpp" "%HERE%..\scriptenemy\modshots.cpp" "%HERE%..\scriptenemy\shot.cpp" "%HERE%..\scriptenemy\kinds.cpp" ^
  "%HERE%..\ids\registry.cpp" "%HERE%..\ids\uuid.cpp" "%HERE%..\ids\json_min.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_modshots.exe" || exit /b 1
"%OUT%\test_modshots.exe" || exit /b 1
echo == picture shapes: the HUD converters' and the effect camera's ports against the originals (16:9: identical)
%CXX% /DHOD_PORT_TEST "%HERE%test_widescreen_ports.cpp" "%HERE%..\ports\widescreen_ports.cpp" ^
  "%HERE%..\chars\looks.cpp" "%HERE%..\chars\looks_stage.cpp" "%HERE%..\chars\notinstalled.cpp" "%HERE%..\ids\uuid.cpp" "%HERE%..\ids\json_min.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_widescreen_ports.exe" || exit /b 1
"%OUT%\test_widescreen_ports.exe" || exit /b 1
echo == damage and heal numbers over 9999: the ports against the originals, and every digit drawn
%CXX% /DHOD_PORT_TEST "%HERE%test_bignumbers.cpp" "%HERE%..\ports\bignumbers.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_bignumbers.exe" || exit /b 1
"%OUT%\test_bignumbers.exe" || exit /b 1
echo == heap-grow: the sound heap's ports against the game's originals, and its growth
%CXX% /DHOD_PORT_TEST "%HERE%test_soundheap.cpp" "%HERE%..\ports\soundheap.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_soundheap.exe" || exit /b 1
"%OUT%\test_soundheap.exe" || exit /b 1
echo == heap-grow: the sound heap above 0xE0000000, with the 0x1000 the generated code adds there on Android
%CXX% /UREX_PHYSICAL_OFFSET_IN_CODE /DREX_PHYSICAL_OFFSET_IN_CODE=1 /DHOD_PORT_TEST "%HERE%test_soundheap.cpp" ^
  "%HERE%..\ports\soundheap.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_soundheap1.exe" || exit /b 1
"%OUT%\test_soundheap1.exe" || exit /b 1
echo == guest addresses: every helper goes through hod::GuestAt
python "%HERE%check_guest_addr.py" || exit /b 1
python "%HERE%..\..\..\scripts\check_exports.py" --selftest || exit /b 1
echo == fixed counts: every one in src\hod and src\online stands in limits_known.txt with its reason (check_limits.py)
python "%HERE%check_limits.py" || exit /b 1
echo == the maker of HarmonyRecomp is named only in the credit and the ported files' notices (check_names.py)
python "%HERE%check_names.py" || exit /b 1
echo == sound-lists: the bank loader's lists on the game's own loader code: its hang and its missing bank, the same within the limits, 100 and 1000 banks
%CXX% /DHOD_PORT_TEST "%HERE%test_soundlists.cpp" "%HERE%..\ports\soundlists.cpp" "%HERE%..\chars\selvoice.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_soundlists.exe" || exit /b 1
"%OUT%\test_soundlists.exe" || exit /b 1
echo == sound-lists: the same with hodai_sound.h as the behaviour engine has it
%CXX% /DHOD_PORT_TEST /DHOD_FORK_HOST=1 "%HERE%test_soundlists.cpp" "%HERE%..\ports\soundlists.cpp" ^
  "%HERE%..\chars\selvoice.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_soundlists_host.exe" || exit /b 1
"%OUT%\test_soundlists_host.exe" || exit /b 1
echo == sound-cues: more than 96 sounds at once and 256 orders in a step on the game's own sound engine, the same within the limits, four threads
%CXX% /DHOD_PORT_TEST "%HERE%test_soundcues.cpp" "%HERE%..\ports\soundcues.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_soundcues.exe" || exit /b 1
"%OUT%\test_soundcues.exe" || exit /b 1
echo == voices: the setting Character voices: who hears a fighting line, on guest memory with a sound bank
%CXX% /DHOD_PORT_TEST "%HERE%test_voices.cpp" "%HERE%..\ports\voices.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_voices.exe" || exit /b 1
"%OUT%\test_voices.exe" || exit /b 1
echo == heap-grow: the object heaps' ports against the game's originals, and their growth
%CXX% /DHOD_PORT_TEST "%HERE%test_objheap.cpp" "%HERE%..\ports\objheap.cpp" "%HERE%..\ports\guestroom.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_objheap.exe" || exit /b 1
"%OUT%\test_objheap.exe" || exit /b 1
echo == file table: it grows past the 16384 records made at boot while the loader runs, 40000 files, five threads
python "%HERE%cut_ports.py" "%HERE%..\ports\chapters_gen.cpp" "%OUT%\filetable_ports.inc" sub_825B5568 sub_825B57D0 || exit /b 1
%CXX% /DHOD_PORT_TEST /I "%OUT%" "%HERE%test_filetable.cpp" "%HERE%..\ports\filetable.cpp" "%HERE%..\ports\guestroom.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_filetable.exe" || exit /b 1
"%OUT%\test_filetable.exe" || exit /b 1
echo == enemy admission: a mod chapter makes enemies while there is room, and counts what it refuses
%CXX% /DHOD_PORT_TEST "%HERE%test_admit.cpp" "%HERE%..\levelrules\admit.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_admit.exe" || exit /b 1
"%OUT%\test_admit.exe" || exit /b 1
echo == needed enemies: the bosses and the enemies the stage waits for are made in a full level
%CXX% /DHOD_PORT_TEST "%HERE%test_needed.cpp" "%HERE%..\levelrules\needed.cpp" "%HERE%..\levelrules\admit.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_needed.exe" || exit /b 1
"%OUT%\test_needed.exe" || exit /b 1
echo == stage kind: a mod chapter's rules start when the game has taken the stage's index, not at the stage task's enter
%CXX% /DHOD_PORT_TEST "%HERE%test_stagekind.cpp" "%HERE%..\levelrules\stagekind.cpp" "%HERE%..\levelrules\admit.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_stagekind.exe" || exit /b 1
"%OUT%\test_stagekind.exe" || exit /b 1
echo == online: a new member's first messages wait for the host's commit (the network library's own pause, on its code)
%CXX% /DHOD_PORT_TEST "%HERE%test_newmember.cpp" "%HERE%..\..\online\game\newmember_game.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_newmember.exe" || exit /b 1
"%OUT%\test_newmember.exe" || exit /b 1
echo == online: a newcomer who is lost while the host adds it (on the network library's code)
%CXX% /DHOD_PORT_TEST "%HERE%test_memberlost.cpp" "%HERE%..\..\online\game\memberlost_game.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_memberlost.exe" || exit /b 1
"%OUT%\test_memberlost.exe" || exit /b 1
echo == online: the network library's crash, freeze, refused join, lost place, clock and host change (on its own code)
%CXX% /DHOD_PORT_TEST "%HERE%test_netlib.cpp" "%HERE%..\..\online\game\netlib_game.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_netlib.exe" || exit /b 1
"%OUT%\test_netlib.exe" || exit /b 1
echo == entity-table-grow: the handle table's reset and take ports against the game's originals, and the growth
%CXX% /DHOD_PORT_TEST "%HERE%test_entitytable.cpp" "%HERE%..\ports\entitytable.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_entitytable.exe" || exit /b 1
"%OUT%\test_entitytable.exe" || exit /b 1
echo == render-lists-grow: the render list unlock's port against the game's original, its capacity check, the scaled setup
%CXX% /DHOD_PORT_TEST "%HERE%test_renderlists.cpp" "%HERE%..\ports\renderlists.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_renderlists.exe" || exit /b 1
"%OUT%\test_renderlists.exe" || exit /b 1
echo == textures: the pool of every index, a texture that can't be had gets the clear stand-in, the materials grow
%CXX% /DHOD_PORT_TEST "%HERE%test_texpool.cpp" "%HERE%..\ports\texpool.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_texpool.exe" || exit /b 1
"%OUT%\test_texpool.exe" || exit /b 1
echo == command list chains: four render workers, 40000 pictures in a layer, playback's depth, no memory
%CXX% /DHOD_PORT_TEST "%HERE%test_listchain.cpp" "%HERE%..\ports\listchain.cpp" "%HERE%..\ports\renderlists.cpp" ^
  "%HERE%..\ports\offscreen.cpp" "%HERE%..\ports\drawlayers.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_listchain.exe" || exit /b 1
"%OUT%\test_listchain.exe" || exit /b 1
echo == quiet waits: when the chip is behind, and the two loops against the game's originals
%CXX% /EHs /EHc- /DHOD_PORT_TEST "%HERE%test_quietwait.cpp" "%HERE%..\ports\quietwait.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_quietwait.exe" || exit /b 1
"%OUT%\test_quietwait.exe" || exit /b 1
echo == frame scratch: the render workers' scratch memory against the game's originals, and past its end
%CXX% /DHOD_PORT_TEST "%HERE%test_scratch.cpp" "%HERE%..\ports\scratch.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_scratch.exe" || exit /b 1
"%OUT%\test_scratch.exe" || exit /b 1
echo == Japanese letters in every language: the text draw and the font's letter lookup against the game's originals, texts of two fonts
%CXX% /DHOD_PORT_TEST "%HERE%test_mixedtext.cpp" "%HERE%..\ports\mixedtext.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_mixedtext.exe" || exit /b 1
"%OUT%\test_mixedtext.exe" || exit /b 1
echo == names no font can draw: the rule, the member's name for the game, Player N by the place in the room
%CXX% /DHOD_PORT_TEST "%HERE%test_drawnname.cpp" "%HERE%..\ports\drawnname_game.cpp" "%HERE%..\texts.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_drawnname.exe" || exit /b 1
"%OUT%\test_drawnname.exe" || exit /b 1
echo == draw-layers-grow: the scene layer add, push and clear ports against the game's originals, 40000 pictures in a layer
%CXX% /DHOD_PORT_TEST "%HERE%test_drawlayers.cpp" "%HERE%..\ports\drawlayers.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_drawlayers.exe" || exit /b 1
"%OUT%\test_drawlayers.exe" || exit /b 1
echo == off-screen pictures: what is not built or recorded lies far outside by the game's own draw, the sort's order stays
%CXX% /DHOD_PORT_TEST "%HERE%test_offscreen.cpp" "%HERE%..\ports\offscreen.cpp" "%HERE%..\ports\drawlayers.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_offscreen.exe" || exit /b 1
"%OUT%\test_offscreen.exe" || exit /b 1
echo == sprite weights: the sprite shaders' frc becomes a getWeights fetch of their page, nothing else changes
%CXX% "%HERE%test_spriteweight.cpp" "%HERE%..\ports\spriteweight.cpp" "%HERE%..\shader_arc.cpp" ^
  "%SDK%\lib\cmake\rexglue\rexglue_host_alloc_stub.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_spriteweight.exe" ^
  /link "%SDK%\lib\rexbase.lib" || exit /b 1
for %%D in ("%SDK%\bin\*.dll") do copy /y "%%D" "%OUT%\" >nul || exit /b 1
if defined HOD_SHADER_ARC ("%OUT%\test_spriteweight.exe" "%HOD_SHADER_ARC%" || exit /b 1) else ("%OUT%\test_spriteweight.exe" || exit /b 1)
echo == a player the camera holds in a long fall stands still on the screen
%CXX% "%HERE%test_heldview.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_heldview.exe" || exit /b 1
"%OUT%\test_heldview.exe" || exit /b 1
echo == solids: points, lines and touch queries in the collision world against the game's originals
%CXX% /DHOD_PORT_TEST "%HERE%test_solids.cpp" "%HERE%..\ports\solids.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_solids.exe" || exit /b 1
"%OUT%\test_solids.exe" || exit /b 1
echo == effects: an effect's look-up, update and draw against the game's originals, with one lock instead of three
%CXX% /DHOD_PORT_TEST "%HERE%test_effects.cpp" "%HERE%..\ports\effects.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_effects.exe" || exit /b 1
"%OUT%\test_effects.exe" || exit /b 1
echo == Character Select's voice for mod characters: banks loaded on demand, the confirm that waits, the unloads
%CXX% "%HERE%test_selvoice.cpp" "%HERE%..\chars\selvoice.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_selvoice.exe" || exit /b 1
"%OUT%\test_selvoice.exe" || exit /b 1
echo == Character Select by UUID: the list, the ports against the generated originals (stock), 40 rows, saved palettes
%CXX% /DHOD_PORT_TEST "%HERE%test_char_select.cpp" "%HERE%..\chars\looks.cpp" "%HERE%..\chars\looks_net.cpp" "%HERE%..\chars\select.cpp" "%HERE%..\texts.cpp" "%HERE%..\ports\char_select.cpp" ^
  "%HERE%..\chars\looks_picker.cpp" "%HERE%..\ports\looks_picker_game.cpp" ^
  "%HERE%..\chars\palette_hold.cpp" "%HERE%..\chars\palette_set.cpp" "%HERE%..\chars\palette.cpp" ^
  "%HERE%..\chars\table_build.cpp" "%HERE%..\chars\modules.cpp" "%HERE%..\chars\rows.cpp" "%HERE%..\chars\rows_save.cpp" ^
  "%HERE%..\ports\savefile.cpp" "%HERE%..\ports\save_meta.cpp" ^
  "%HERE%..\chars\chars.cpp" "%HERE%..\ids\uuid.cpp" "%HERE%..\ids\json_min.cpp" "%HERE%..\ids\registry.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_char_select.exe" || exit /b 1
"%OUT%\test_char_select.exe" || exit /b 1
echo == the menu book's player cards: the ports against the game's originals (stock), 400 characters, a lobby of mod characters
%CXX% /DHOD_PORT_TEST "%HERE%test_book_cards.cpp" "%HERE%..\ports\book_cards.cpp" ^
  "%HERE%..\chars\looks.cpp" "%HERE%..\chars\looks_stage.cpp" "%HERE%..\chars\notinstalled.cpp" "%HERE%..\ids\uuid.cpp" "%HERE%..\ids\json_min.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_book_cards.exe" || exit /b 1
"%OUT%\test_book_cards.exe" || exit /b 1
echo == ports: no whole-function port bypasses a call redirect or mid-asm hook (mid-asm part needs a generated tree)
if defined GENTREE (
  python "%HERE%..\ports\check_port_redirects.py" "%REPO%generated\default" || exit /b 1
) else (
  python "%HERE%..\ports\check_port_redirects.py" --no-generated-ok || exit /b 1
)
echo == frame pacing: Brauner's spawner and state-7 handler against the game's originals, and their rate
%CXX% /DHOD_PORT_TEST "%HERE%test_fs_brauner.cpp" "%HERE%..\ports\fs_brauner.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_fs_brauner.exe" || exit /b 1
"%OUT%\test_fs_brauner.exe" || exit /b 1
echo == frame pacing: the Dead Warrior's think against the game's originals, and their rate
%CXX% /DHOD_PORT_TEST "%HERE%test_fs_deadwarrior.cpp" "%HERE%..\ports\fs_deadwarrior.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_fs_deadwarrior.exe" || exit /b 1
"%OUT%\test_fs_deadwarrior.exe" || exit /b 1
echo == frame pacing: how fast enemies sink whose think writes the fall speed anew, with the game's own collision step
%CXX% /DHOD_PORT_TEST "%HERE%test_enemy_fall.cpp" "%HERE%..\ports\fs_deadwarrior.cpp" "%HERE%..\grab\grab.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_enemy_fall.exe" || exit /b 1
"%OUT%\test_enemy_fall.exe" || exit /b 1
echo == frame pacing: Aliorumnas's think against the game's originals, and their rate
%CXX% /DHOD_PORT_TEST "%HERE%test_fs_aliothink.cpp" "%HERE%..\ports\fs_aliothink.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_fs_aliothink.exe" || exit /b 1
"%OUT%\test_fs_aliothink.exe" || exit /b 1
echo == frame pacing: Aliorumnas's overlay fade and the skill object's think and smoke against the game's originals, and their rate
%CXX% /DHOD_PORT_TEST "%HERE%test_fs_aliorumnas.cpp" "%HERE%..\ports\fs_aliorumnas.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_fs_aliorumnas.exe" || exit /b 1
"%OUT%\test_fs_aliorumnas.exe" || exit /b 1
echo == frame pacing: the Amalaric Sniper's think against the game's originals, and their rate
%CXX% /DHOD_PORT_TEST "%HERE%test_fs_amalaric.cpp" "%HERE%..\ports\fs_amalaric.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_fs_amalaric.exe" || exit /b 1
"%OUT%\test_fs_amalaric.exe" || exit /b 1
echo == frame pacing: the Cave Troll's think against the game's originals, and their rate
%CXX% /DHOD_PORT_TEST "%HERE%test_fs_cavetroll.cpp" "%HERE%..\ports\fs_cavetroll.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_fs_cavetroll.exe" || exit /b 1
"%OUT%\test_fs_cavetroll.exe" || exit /b 1
echo == frame pacing: the Peeping Eye's think and aim against the game's originals, and their rate
%CXX% /DHOD_PORT_TEST "%HERE%test_fs_peepingeye.cpp" "%HERE%..\ports\fs_peepingeye.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_fs_peepingeye.exe" || exit /b 1
"%OUT%\test_fs_peepingeye.exe" || exit /b 1
echo == frame pacing: Death's flying sickle against the game's originals, and their rate
%CXX% /DHOD_PORT_TEST "%HERE%test_fs_deathobj.cpp" "%HERE%..\ports\fs_deathobj.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_fs_deathobj.exe" || exit /b 1
"%OUT%\test_fs_deathobj.exe" || exit /b 1
echo == frame pacing: the Frozen Shade's think, state handler and sparks against the game's originals, and their rate
%CXX% /DHOD_PORT_TEST "%HERE%test_fs_frozenshade.cpp" "%HERE%..\ports\fs_frozenshade.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_fs_frozenshade.exe" || exit /b 1
"%OUT%\test_fs_frozenshade.exe" || exit /b 1
echo == frame pacing: Dracula's orb and flame against the game's originals, and their rate
%CXX% /DHOD_PORT_TEST "%HERE%test_fs_dracula.cpp" "%HERE%..\ports\fs_dracula.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_fs_dracula.exe" || exit /b 1
"%OUT%\test_fs_dracula.exe" || exit /b 1
echo == frame pacing: the Ectoplasm's think against the game's originals, and their rate
%CXX% /DHOD_PORT_TEST "%HERE%test_fs_ectoplasm.cpp" "%HERE%..\ports\fs_ectoplasm.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_fs_ectoplasm.exe" || exit /b 1
"%OUT%\test_fs_ectoplasm.exe" || exit /b 1
echo == frame pacing: the Moldy Corpse's think against the game's originals, and their rate
%CXX% /DHOD_PORT_TEST "%HERE%test_fs_moldycorpse.cpp" "%HERE%..\ports\fs_moldycorpse.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_fs_moldycorpse.exe" || exit /b 1
"%OUT%\test_fs_moldycorpse.exe" || exit /b 1
echo == frame pacing: Menace's bombs and body parts (copy-ports) against the game's originals, and their rate
if defined GENTREE (
  python "%HERE%..\ports\gen_fs_menace.py" check "%REPO%generated\default" || exit /b 1
)
%CXX% /DHOD_PORT_TEST "%HERE%test_fs_menace.cpp" "%HERE%..\ports\fs_menace.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_fs_menace.exe" || exit /b 1
"%OUT%\test_fs_menace.exe" || exit /b 1
echo == frame pacing: Brauner's projectiles (copy-ports) against the game's originals, and their rate
if defined GENTREE (
  python "%HERE%..\ports\gen_fs_brauner_shots.py" check "%REPO%generated\default" || exit /b 1
)
%CXX% /DHOD_PORT_TEST "%HERE%test_fs_brauner_shots.cpp" "%HERE%..\ports\fs_brauner_shots.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_fs_brauner_shots.exe" || exit /b 1
"%OUT%\test_fs_brauner_shots.exe" || exit /b 1
echo == frame pacing: the homing twins p_gs16 / p_mg13 (copy-ports) against the game's originals, and their rate
if defined GENTREE (
  python "%HERE%..\ports\gen_fs_homing.py" check "%REPO%generated\default" || exit /b 1
)
%CXX% /DHOD_PORT_TEST "%HERE%test_fs_homing.cpp" "%HERE%..\ports\fs_homing.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_fs_homing.exe" || exit /b 1
"%OUT%\test_fs_homing.exe" || exit /b 1
echo == frame pacing: Brauner's beam (fs_d_shotramp, copy-port) against the game's original, and its rate
if defined GENTREE (
  python "%HERE%..\ports\gen_fs_d_shotramp.py" check "%REPO%generated\default" || exit /b 1
)
%CXX% /DHOD_PORT_TEST "%HERE%test_fs_d_shotramp.cpp" "%HERE%..\ports\fs_d_shotramp.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_fs_d_shotramp.exe" || exit /b 1
"%OUT%\test_fs_d_shotramp.exe" || exit /b 1
echo == frame pacing: the breath flame (fs_d_shotfriction, copy-port) against the game's original, and its rate
if defined GENTREE (
  python "%HERE%..\ports\gen_fs_d_shotfriction.py" check "%REPO%generated\default" || exit /b 1
)
%CXX% /DHOD_PORT_TEST "%HERE%test_fs_d_shotfriction.cpp" "%HERE%..\ports\fs_d_shotfriction.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_fs_d_shotfriction.exe" || exit /b 1
"%OUT%\test_fs_d_shotfriction.exe" || exit /b 1
echo == frame pacing: the Cave Troll's and Gergoth's hit object (fs_d_trollhit, copy-port) against the game's original, and its rate
if defined GENTREE (
  python "%HERE%..\ports\gen_fs_d_trollhit.py" check "%REPO%generated\default" || exit /b 1
)
%CXX% /DHOD_PORT_TEST "%HERE%test_fs_d_trollhit.cpp" "%HERE%..\ports\fs_d_trollhit.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_fs_d_trollhit.exe" || exit /b 1
"%OUT%\test_fs_d_trollhit.exe" || exit /b 1
echo == frame pacing: the Dead Warrior's death parts (fs_d_dwpart, copy-port) against the game's original, and its rate
if defined GENTREE (
  python "%HERE%..\ports\gen_fs_d_dwpart.py" check "%REPO%generated\default" || exit /b 1
)
%CXX% /DHOD_PORT_TEST "%HERE%test_fs_d_dwpart.cpp" "%HERE%..\ports\fs_d_dwpart.cpp" "%HERE%..\ports\fs_deadwarrior.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_fs_d_dwpart.exe" || exit /b 1
"%OUT%\test_fs_d_dwpart.exe" || exit /b 1
echo == frame pacing: the Harpy's feather (fs_d_feather, copy-port) against the game's original, and its rate
if defined GENTREE (
  python "%HERE%..\ports\gen_fs_d_feather.py" check "%REPO%generated\default" || exit /b 1
)
%CXX% /DHOD_PORT_TEST "%HERE%test_fs_d_feather.cpp" "%HERE%..\ports\fs_d_feather.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_fs_d_feather.exe" || exit /b 1
"%OUT%\test_fs_d_feather.exe" || exit /b 1
echo == frame pacing: the Fleaman and Amalaric Sniper souls' objects (fs_d_ubfade, copy-port) against the game's original, and its rate
if defined GENTREE (
  python "%HERE%..\ports\gen_fs_d_ubfade.py" check "%REPO%generated\default" || exit /b 1
)
%CXX% /DHOD_PORT_TEST "%HERE%test_fs_d_ubfade.cpp" "%HERE%..\ports\fs_d_ubfade.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_fs_d_ubfade.exe" || exit /b 1
"%OUT%\test_fs_d_ubfade.exe" || exit /b 1
echo == frame pacing: the ray sparks of Dracula and Shanoa (fs_d_sptrail, copy-port) against the game's original, and its rate
if defined GENTREE (
  python "%HERE%..\ports\gen_fs_d_sptrail.py" check "%REPO%generated\default" || exit /b 1
)
%CXX% /DHOD_PORT_TEST "%HERE%test_fs_d_sptrail.cpp" "%HERE%..\ports\fs_d_sptrail.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_fs_d_sptrail.exe" || exit /b 1
"%OUT%\test_fs_d_sptrail.exe" || exit /b 1
echo == frame pacing: the turning centres of those rays (fs_d_spcentre, copy-port) against the game's original, and its rate
if defined GENTREE (
  python "%HERE%..\ports\gen_fs_d_spcentre.py" check "%REPO%generated\default" || exit /b 1
)
%CXX% /DHOD_PORT_TEST "%HERE%test_fs_d_spcentre.cpp" "%HERE%..\ports\fs_d_spcentre.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_fs_d_spcentre.exe" || exit /b 1
"%OUT%\test_fs_d_spcentre.exe" || exit /b 1
echo == frame pacing: the thrown bone (copy-port) against the game's original, and their rate
if defined GENTREE (
  python "%HERE%..\ports\gen_fs_boneshot.py" check "%REPO%generated\default" || exit /b 1
)
%CXX% /DHOD_PORT_TEST "%HERE%test_fs_boneshot.cpp" "%HERE%..\ports\fs_boneshot.cpp" "%HERE%..\ports\fs_objgravity.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_fs_boneshot.exe" || exit /b 1
"%OUT%\test_fs_boneshot.exe" || exit /b 1
echo == frame pacing: the thrown axe (copy-port) against the game's original, and their rate
if defined GENTREE (
  python "%HERE%..\ports\gen_fs_axeshot.py" check "%REPO%generated\default" || exit /b 1
)
%CXX% /DHOD_PORT_TEST "%HERE%test_fs_axeshot.cpp" "%HERE%..\ports\fs_axeshot.cpp" "%HERE%..\ports\fs_objgravity.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_fs_axeshot.exe" || exit /b 1
"%OUT%\test_fs_axeshot.exe" || exit /b 1
echo == frame pacing: the shot of Brauner's sekika (copy-port) against the game's original, and their rate
if defined GENTREE (
  python "%HERE%..\ports\gen_fs_sekika.py" check "%REPO%generated\default" || exit /b 1
)
%CXX% /DHOD_PORT_TEST "%HERE%test_fs_sekika.cpp" "%HERE%..\ports\fs_sekika.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_fs_sekika.exe" || exit /b 1
"%OUT%\test_fs_sekika.exe" || exit /b 1
echo == frame pacing: the Minotaur's thrown piece (copy-port) against the game's original, and their rate
if defined GENTREE (
  python "%HERE%..\ports\gen_fs_minoshot.py" check "%REPO%generated\default" || exit /b 1
)
%CXX% /DHOD_PORT_TEST "%HERE%test_fs_minoshot.cpp" "%HERE%..\ports\fs_minoshot.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_fs_minoshot.exe" || exit /b 1
"%OUT%\test_fs_minoshot.exe" || exit /b 1
echo == frame pacing: the Moldy Corpse's parts (copy-port) against the game's original, and their rate
if defined GENTREE (
  python "%HERE%..\ports\gen_fs_moldypart.py" check "%REPO%generated\default" || exit /b 1
)
%CXX% /DHOD_PORT_TEST "%HERE%test_fs_moldypart.cpp" "%HERE%..\ports\fs_moldypart.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_fs_moldypart.exe" || exit /b 1
"%OUT%\test_fs_moldypart.exe" || exit /b 1
echo == frame pacing: the gravity many objects share (copy-port) against the game's original, and their rate
if defined GENTREE (
  python "%HERE%..\ports\gen_fs_objgravity.py" check "%REPO%generated\default" || exit /b 1
)
%CXX% /DHOD_PORT_TEST "%HERE%test_fs_objgravity.cpp" "%HERE%..\ports\fs_objgravity.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_fs_objgravity.exe" || exit /b 1
"%OUT%\test_fs_objgravity.exe" || exit /b 1
echo == frame pacing: the ram02 beams (copy-ports) against the game's original, and their rate
if defined GENTREE (
  python "%HERE%..\ports\gen_fs_ram02.py" check "%REPO%generated\default" || exit /b 1
)
%CXX% /DHOD_PORT_TEST "%HERE%test_fs_ram02.cpp" "%HERE%..\ports\fs_ram02.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_fs_ram02.exe" || exit /b 1
"%OUT%\test_fs_ram02.exe" || exit /b 1
echo == frame pacing: the player's mist (copy-port) against the game's original, and their rate
if defined GENTREE (
  python "%HERE%..\ports\gen_fs_misttrail.py" check "%REPO%generated\default" || exit /b 1
)
%CXX% /DHOD_PORT_TEST "%HERE%test_fs_misttrail.cpp" "%HERE%..\ports\fs_misttrail.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_fs_misttrail.exe" || exit /b 1
"%OUT%\test_fs_misttrail.exe" || exit /b 1
echo == frame pacing: the skill objects p_mg15 / p_mg14 appear and vanish (copy-ports) against the game's original, and their rate
if defined GENTREE (
  python "%HERE%..\ports\gen_fs_mgappear.py" check "%REPO%generated\default" || exit /b 1
)
%CXX% /DHOD_PORT_TEST "%HERE%test_fs_mgappear.cpp" "%HERE%..\ports\fs_mgappear.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_fs_mgappear.exe" || exit /b 1
"%OUT%\test_fs_mgappear.exe" || exit /b 1
echo == frame pacing: the water splashes fade (copy-ports) against the game's original, and their rate
if defined GENTREE (
  python "%HERE%..\ports\gen_fs_splash.py" check "%REPO%generated\default" || exit /b 1
)
%CXX% /DHOD_PORT_TEST "%HERE%test_fs_splash.cpp" "%HERE%..\ports\fs_splash.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_fs_splash.exe" || exit /b 1
"%OUT%\test_fs_splash.exe" || exit /b 1
echo == frame pacing: the Frozen Shade's ice puff (fs_d_icebreath, copy-ports) against the game's originals, and its rate
if defined GENTREE (
  python "%HERE%..\ports\gen_fs_d_icebreath.py" check "%REPO%generated\default" || exit /b 1
)
%CXX% /DHOD_PORT_TEST "%HERE%test_fs_d_icebreath.cpp" "%HERE%..\ports\fs_d_icebreath.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_fs_d_icebreath.exe" || exit /b 1
"%OUT%\test_fs_d_icebreath.exe" || exit /b 1
echo == frame pacing: the breath emitter (fs_d_breathemit, copy-ports) against the game's originals, and its rate
if defined GENTREE (
  python "%HERE%..\ports\gen_fs_d_breathemit.py" check "%REPO%generated\default" || exit /b 1
)
%CXX% /DHOD_PORT_TEST "%HERE%test_fs_d_breathemit.cpp" "%HERE%..\ports\fs_d_breathemit.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_fs_d_breathemit.exe" || exit /b 1
"%OUT%\test_fs_d_breathemit.exe" || exit /b 1
echo == frame pacing: batch E (copy-ports: spells, effects, parts) against the game's originals, and their rate
if defined GENTREE (
  python "%HERE%..\ports\gen_fs_e.py" check "%REPO%generated\default" || exit /b 1
)
%CXX% /DHOD_PORT_TEST "%HERE%test_fs_e_magic.cpp" "%HERE%..\ports\fs_e_magic.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_fs_e_magic.exe" || exit /b 1
"%OUT%\test_fs_e_magic.exe" || exit /b 1
%CXX% /DHOD_PORT_TEST "%HERE%test_fs_e_effects.cpp" "%HERE%..\ports\fs_e_effects.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_fs_e_effects.exe" || exit /b 1
"%OUT%\test_fs_e_effects.exe" || exit /b 1
%CXX% /DHOD_PORT_TEST "%HERE%test_fs_e_parts.cpp" "%HERE%..\ports\fs_e_parts.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_fs_e_parts.exe" || exit /b 1
"%OUT%\test_fs_e_parts.exe" || exit /b 1
echo == frame pacing: batch F's shots and the shots' own move (copy-ports) against the game's originals, and their rate
if defined GENTREE (
  python "%HERE%..\ports\gen_fs_f_shots.py" check "%REPO%generated\default" || exit /b 1
)
%CXX% /DHOD_PORT_TEST "%HERE%test_fs_f_mg14bottle.cpp" "%HERE%..\ports\fs_f_mg14bottle.cpp" "%HERE%..\ports\fs_objgravity.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_fs_f_mg14bottle.exe" || exit /b 1
"%OUT%\test_fs_f_mg14bottle.exe" || exit /b 1
%CXX% /DHOD_PORT_TEST "%HERE%test_fs_f_sniperarrow.cpp" "%HERE%..\ports\fs_f_sniperarrow.cpp" "%HERE%..\ports\fs_objgravity.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_fs_f_sniperarrow.exe" || exit /b 1
"%OUT%\test_fs_f_sniperarrow.exe" || exit /b 1
%CXX% /DHOD_PORT_TEST "%HERE%test_fs_f_harpyshot.cpp" "%HERE%..\ports\fs_f_harpyshot.cpp" "%HERE%..\ports\fs_objgravity.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_fs_f_harpyshot.exe" || exit /b 1
"%OUT%\test_fs_f_harpyshot.exe" || exit /b 1
%CXX% /DHOD_PORT_TEST "%HERE%test_fs_f_objmove.cpp" "%HERE%..\ports\fs_f_objmove.cpp" "%HERE%..\ports\fs_objgravity.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_fs_f_objmove.exe" || exit /b 1
"%OUT%\test_fs_f_objmove.exe" || exit /b 1
echo == frame pacing: the Harpy's think (copy-port) against the game's original, and its wind-up's and kick's rate
if defined GENTREE (
  python "%HERE%..\ports\gen_fs_harpy.py" check "%REPO%generated\default" || exit /b 1
)
%CXX% /DHOD_PORT_TEST "%HERE%test_fs_harpy.cpp" "%HERE%..\ports\fs_harpy.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_fs_harpy.exe" || exit /b 1
"%OUT%\test_fs_harpy.exe" || exit /b 1
echo == frame pacing: souls and enemies inside the game's DLLs (copy-ports) against the DLLs' originals, and their rate
python "%HERE%..\ports\check_movable.py" || exit /b 1
if defined GENTREE (
  python "%HERE%..\ports\gen_fs_f_dlls.py" check "%REPO%generated\default" || exit /b 1
)
%CXX% /DHOD_PORT_TEST "%HERE%test_fs_f_dllshots.cpp" "%HERE%..\ports\fs_f_dllbat.cpp" "%HERE%..\ports\fs_f_dllcrow.cpp" "%HERE%..\ports\fs_f_dllghost.cpp" "%HERE%..\ports\fs_f_dllkillerfish.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_fs_f_dllshots.exe" || exit /b 1
"%OUT%\test_fs_f_dllshots.exe" || exit /b 1
%CXX% /DHOD_PORT_TEST "%HERE%test_fs_f_dllenemies.cpp" "%HERE%..\ports\fs_f_dllgaibon.cpp" "%HERE%..\ports\fs_f_dllukoback.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_fs_f_dllenemies.exe" || exit /b 1
"%OUT%\test_fs_f_dllenemies.exe" || exit /b 1
echo == frame pacing: the DLC walkers' drop to their first floor, in custom levels only, against the modules' own
%CXX% /DHOD_PORT_TEST "%HERE%test_fs_dllfall.cpp" "%HERE%..\ports\fs_f_dllframes.cpp" ^
  "%HERE%..\ports\fs_fall_fcaxe.cpp" "%HERE%..\ports\fs_fall_fcbonep.cpp" "%HERE%..\ports\fs_fall_fcfranc.cpp" "%HERE%..\ports\fs_fall_fclance.cpp" "%HERE%..\ports\fs_fall_fcmummy.cpp" "%HERE%..\ports\fs_fall_fcnomi.cpp" "%HERE%..\ports\fs_fall_fcpanther.cpp" "%HERE%..\ports\fs_fall_fcredskl.cpp" "%HERE%..\ports\fs_fall_fcskl.cpp" "%HERE%..\ports\fs_fall_fczombi.cpp" "%HERE%..\ports\fs_fall_fufugubara.cpp" "%HERE%..\ports\fs_fall_fuhiguruma.cpp" "%HERE%..\ports\fs_fall_fuhisyouka.cpp" "%HERE%..\ports\fs_fall_fukyokotsu.cpp" "%HERE%..\ports\fs_fall_fuhbsr.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_fs_dllfall.exe" || exit /b 1
"%OUT%\test_fs_dllfall.exe" || exit /b 1
echo == frame pacing: batch F's skills, beam, sparks and Menace's roll (copy-ports) against the game's originals, and their rate
if defined GENTREE (
  python "%HERE%..\ports\gen_fs_f_skills.py" check "%REPO%generated\default" || exit /b 1
)
%CXX% /DHOD_PORT_TEST "%HERE%test_fs_f_skill41.cpp" "%HERE%..\ports\fs_f_skill41.cpp" "%HERE%..\ports\fs_objgravity.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_fs_f_skill41.exe" || exit /b 1
"%OUT%\test_fs_f_skill41.exe" || exit /b 1
%CXX% /DHOD_PORT_TEST "%HERE%test_fs_f_bodyparts.cpp" "%HERE%..\ports\fs_f_bodyparts.cpp" "%HERE%..\ports\fs_objgravity.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_fs_f_bodyparts.exe" || exit /b 1
"%OUT%\test_fs_f_bodyparts.exe" || exit /b 1
%CXX% /DHOD_PORT_TEST "%HERE%test_fs_f_menaceroll.cpp" "%HERE%..\ports\fs_f_menaceroll.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_fs_f_menaceroll.exe" || exit /b 1
"%OUT%\test_fs_f_menaceroll.exe" || exit /b 1
%CXX% /DHOD_PORT_TEST "%HERE%test_fs_f_ram0b.cpp" "%HERE%..\ports\fs_f_ram0b.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_fs_f_ram0b.exe" || exit /b 1
"%OUT%\test_fs_f_ram0b.exe" || exit /b 1
%CXX% /DHOD_PORT_TEST "%HERE%test_fs_f_alioshot.cpp" "%HERE%..\ports\fs_f_alioshot.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_fs_f_alioshot.exe" || exit /b 1
"%OUT%\test_fs_f_alioshot.exe" || exit /b 1
%CXX% /DHOD_PORT_TEST "%HERE%test_fs_f_sparks.cpp" "%HERE%..\ports\fs_f_sparks.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_fs_f_sparks.exe" || exit /b 1
"%OUT%\test_fs_f_sparks.exe" || exit /b 1
%CXX% /DHOD_PORT_TEST "%HERE%test_fs_f_yorickskull.cpp" "%HERE%..\ports\fs_f_yorickskull.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_fs_f_yorickskull.exe" || exit /b 1
"%OUT%\test_fs_f_yorickskull.exe" || exit /b 1
echo == frame pacing: batch F's dying parts, the Sniper's arrow ring, Buer and the breaking wall (copy-ports) against the game's originals, and their rate
if defined GENTREE (
  python "%HERE%..\ports\gen_fs_f_parts.py" check "%REPO%generated\default" || exit /b 1
)
%CXX% /DHOD_PORT_TEST "%HERE%test_fs_f_minopart.cpp" "%HERE%..\ports\fs_f_minopart.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_fs_f_minopart.exe" || exit /b 1
"%OUT%\test_fs_f_minopart.exe" || exit /b 1
%CXX% /DHOD_PORT_TEST "%HERE%test_fs_f_succ.cpp" "%HERE%..\ports\fs_f_succ.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_fs_f_succ.exe" || exit /b 1
"%OUT%\test_fs_f_succ.exe" || exit /b 1
%CXX% /DHOD_PORT_TEST "%HERE%test_fs_f_grasha.cpp" "%HERE%..\ports\fs_f_grasha.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_fs_f_grasha.exe" || exit /b 1
"%OUT%\test_fs_f_grasha.exe" || exit /b 1
%CXX% /DHOD_PORT_TEST "%HERE%test_fs_f_ent.cpp" "%HERE%..\ports\fs_f_ent.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_fs_f_ent.exe" || exit /b 1
"%OUT%\test_fs_f_ent.exe" || exit /b 1
%CXX% /DHOD_PORT_TEST "%HERE%test_fs_f_amalafire.cpp" "%HERE%..\ports\fs_f_amalafire.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_fs_f_amalafire.exe" || exit /b 1
"%OUT%\test_fs_f_amalafire.exe" || exit /b 1
%CXX% /DHOD_PORT_TEST "%HERE%test_fs_f_buer.cpp" "%HERE%..\ports\fs_f_buer.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_fs_f_buer.exe" || exit /b 1
"%OUT%\test_fs_f_buer.exe" || exit /b 1
%CXX% /DHOD_PORT_TEST "%HERE%test_fs_f_gyuka.cpp" "%HERE%..\ports\fs_f_gyuka.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_fs_f_gyuka.exe" || exit /b 1
"%OUT%\test_fs_f_gyuka.exe" || exit /b 1
echo == frame pacing: batch G, Gergoth, effects, skills, the menus and the camera, four DLLs (copy-ports) against the game's originals, and their rate
if defined GENTREE (
  python "%HERE%..\ports\gen_fs_g.py" check "%REPO%generated\default" || exit /b 1
)
%CXX% /DHOD_PORT_TEST "%HERE%test_fs_g_gergoth.cpp" "%HERE%..\ports\fs_g_gergoth.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_fs_g_gergoth.exe" || exit /b 1
"%OUT%\test_fs_g_gergoth.exe" || exit /b 1
%CXX% /DHOD_PORT_TEST "%HERE%test_fs_g_effects.cpp" "%HERE%..\ports\fs_g_effects.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_fs_g_effects.exe" || exit /b 1
"%OUT%\test_fs_g_effects.exe" || exit /b 1
%CXX% /DHOD_PORT_TEST "%HERE%test_fs_g_skills.cpp" "%HERE%..\ports\fs_g_skills.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_fs_g_skills.exe" || exit /b 1
"%OUT%\test_fs_g_skills.exe" || exit /b 1
%CXX% /DHOD_PORT_TEST "%HERE%test_fs_g_menus.cpp" "%HERE%..\ports\fs_g_menus.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_fs_g_menus.exe" || exit /b 1
"%OUT%\test_fs_g_menus.exe" || exit /b 1
%CXX% /DHOD_PORT_TEST "%HERE%test_fs_g_dlls.cpp" "%HERE%..\ports\fs_g_dllgaibonsoul.cpp" "%HERE%..\ports\fs_g_dlldracula.cpp" "%HERE%..\ports\fs_g_dllukofire.cpp" "%HERE%..\ports\fs_g_dllberrigan.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_fs_g_dlls.exe" || exit /b 1
"%OUT%\test_fs_g_dlls.exe" || exit /b 1
echo == frame pacing: batch F's bosses (Brauner, his creature and cloud, Dracula's bob, Death) and Holy Lightning (copy-ports) against the game's originals, and their rate
if defined GENTREE (
  python "%HERE%..\ports\gen_fs_f_bosses.py" check "%REPO%generated\default" || exit /b 1
)
%CXX% /DHOD_PORT_TEST "%HERE%test_fs_f_braunermove.cpp" "%HERE%..\ports\fs_f_braunermove.cpp" "%HERE%..\ports\fs_brauner.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_fs_f_braunermove.exe" || exit /b 1
"%OUT%\test_fs_f_braunermove.exe" || exit /b 1
%CXX% /DHOD_PORT_TEST "%HERE%test_fs_f_braunerbeast.cpp" "%HERE%..\ports\fs_f_braunerbeast.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_fs_f_braunerbeast.exe" || exit /b 1
"%OUT%\test_fs_f_braunerbeast.exe" || exit /b 1
%CXX% /DHOD_PORT_TEST "%HERE%test_fs_f_dokurolls.cpp" "%HERE%..\ports\fs_f_dokurolls.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_fs_f_dokurolls.exe" || exit /b 1
"%OUT%\test_fs_f_dokurolls.exe" || exit /b 1
%CXX% /DHOD_PORT_TEST "%HERE%test_fs_f_drabob.cpp" "%HERE%..\ports\fs_f_drabob.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_fs_f_drabob.exe" || exit /b 1
"%OUT%\test_fs_f_drabob.exe" || exit /b 1
%CXX% /DHOD_PORT_TEST "%HERE%test_fs_f_scythe.cpp" "%HERE%..\ports\fs_f_scythe.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_fs_f_scythe.exe" || exit /b 1
"%OUT%\test_fs_f_scythe.exe" || exit /b 1
%CXX% /DHOD_PORT_TEST "%HERE%test_fs_f_deathpart.cpp" "%HERE%..\ports\fs_f_deathpart.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_fs_f_deathpart.exe" || exit /b 1
"%OUT%\test_fs_f_deathpart.exe" || exit /b 1
%CXX% /DHOD_PORT_TEST "%HERE%test_fs_f_holylightning.cpp" "%HERE%..\ports\fs_f_holylightning.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_fs_f_holylightning.exe" || exit /b 1
"%OUT%\test_fs_f_holylightning.exe" || exit /b 1
echo == moveslots: the item-id codec and the central decoders' ports against the game's originals
if defined GENTREE (
  python "%HERE%..\items\gen_items_ports.py" --check "%REPO%generated\default" || exit /b 1
  python "%HERE%..\items\gen_items_walks.py" --check "%REPO%generated\default" || exit /b 1
)
python "%HERE%cut_ports.py" "%HERE%..\items\items_walks.cpp" "%OUT%\equip_ports.inc" sub_8245A000 || exit /b 1
%CXX% /DHOD_PORT_TEST /I "%OUT%" "%HERE%test_items.cpp" "%HERE%..\items\items.cpp" "%HERE%..\items\items_inv.cpp" "%HERE%..\items\items_ports.cpp" "%HERE%..\items\packrows.cpp" ^
  "%HERE%..\chars\equip.cpp" "%HERE%..\chars\chars.cpp" "%HERE%..\ids\uuid.cpp" "%HERE%..\items\items_decl.cpp" "%HERE%..\items\items_shots.cpp" "%HERE%..\ids\json_min.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_items.exe" || exit /b 1
"%OUT%\test_items.exe" || exit /b 1
echo == copied skills: cast by the character as the original, tied shots too
python "%HERE%walks_extract.py" "%OUT%\castas_ports.inc" sub_82450C88 sub_824501D0 sub_82448600 sub_824504F0 sub_82534A18 || exit /b 1
python "%HERE%cut_block.py" "%OUT%\castas_cuts.inc" sub_824626F0 loc_82463014 loc_824630C8 sub_82445D78 loc_82446080 "clrlwi r11,r3,16" || exit /b 1
%CXX% /DHOD_PORT_TEST /I "%OUT%" "%HERE%test_castas.cpp" "%HERE%..\items\castas.cpp" "%HERE%..\items\items_shots.cpp" "%HERE%..\items\items.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_castas.exe" || exit /b 1
"%OUT%\test_castas.exe" || exit /b 1
echo == dark magic, spirits and beasts of the packages: their tables loaded, found, counted, listed and dropped
python "%HERE%walks_extract.py" "%OUT%\packrows_ports.inc" sub_82437DC8 || exit /b 1
%CXX% /DHOD_PORT_TEST /I "%OUT%" "%HERE%test_packrows.cpp" "%HERE%..\items\packrows.cpp" "%HERE%..\items\packrows_game.cpp" "%HERE%..\items\items.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_packrows.exe" || exit /b 1
"%OUT%\test_packrows.exe" || exit /b 1
echo == moveslots: a mod skill item's shot by item UUID (the DLC shot registry lookup 82486AB0)
%CXX% /DHOD_PORT_TEST "%HERE%test_items_shots.cpp" "%HERE%..\items\items_shots.cpp" "%HERE%..\items\items_decl.cpp" ^
  "%HERE%..\items\items.cpp" "%HERE%..\ids\json_min.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_items_shots.exe" || exit /b 1
"%OUT%\test_items_shots.exe" || exit /b 1
echo == copied skills: the original's shot with the copy's own row, also for what the shot makes later
%CXX% /DHOD_PORT_TEST "%HERE%test_shotcopies.cpp" "%HERE%..\items\shotcopies.cpp" "%HERE%..\items\shots_game.cpp" "%HERE%..\items\items_shots.cpp" ^
  "%HERE%..\items\items.cpp" "%HERE%..\ids\uuid.cpp" "%HERE%..\ids\json_min.cpp" "%HERE%..\ids\registry.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_shotcopies.exe" || exit /b 1
"%OUT%\test_shotcopies.exe" || exit /b 1
echo == moveslots: mastery past the stock words (index 50 and up, extension ids)
%CXX% /DHOD_PORT_TEST "%HERE%test_items_mastery.cpp" "%HERE%..\items\items_mastery.cpp" "%HERE%..\items\items.cpp" "%HERE%..\ids\uuid.cpp" "%HERE%..\ids\json_min.cpp" "%HERE%..\ids\registry.cpp" ^
  "%HERE%..\ids\uuid.cpp" "%HERE%..\ids\json_min.cpp" "%HERE%..\ids\registry.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_items_mastery.exe" || exit /b 1
"%OUT%\test_items_mastery.exe" || exit /b 1
echo == moveslots: the extension inventory around replays
python "%HERE%extract_ports.py" "%HERE%..\ports\chars_wide_gen.cpp" "%OUT%\replay_profile_ports.inc" sub_82478148 sub_82478540 || exit /b 1
%CXX% /DHOD_PORT_TEST /I "%OUT%" "%HERE%test_items_replay.cpp" "%HERE%..\bestiary.cpp" "%HERE%..\items\items_replay.cpp" "%HERE%..\items\items_inv.cpp" ^
  "%HERE%..\items\items_mastery.cpp" "%HERE%..\items\items.cpp" "%HERE%..\ids\uuid.cpp" "%HERE%..\ids\json_min.cpp" "%HERE%..\ids\registry.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_items_replay.exe" || exit /b 1
"%OUT%\test_items_replay.exe" || exit /b 1
echo == replays by UUID: the OHRP chunk, the stream walk, the mapping (replay_ids.h)
%CXX% /DHOD_PORT_TEST "%HERE%test_replay_ids.cpp" "%HERE%..\play\replay_ids.cpp" "%HERE%..\ids\uuid.cpp" "%HERE%..\chars\palette.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_replay_ids.exe" || exit /b 1
"%OUT%\test_replay_ids.exe" || exit /b 1
echo == a replay's packing and unpacking: a thread that is finished before its maker goes on, on the game's own code (replay_job.h)
%CXX% /EHs /EHc- /DHOD_PORT_TEST "%HERE%test_replay_job.cpp" "%HERE%..\play\replay_job.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_replay_job.exe" || exit /b 1
"%OUT%\test_replay_job.exe" || exit /b 1
echo == a replay frame's enemy step: marked when recorded, the same when played (replay_step.h, framestep.h)
%CXX% /DHOD_PORT_TEST "%HERE%test_replay_step.cpp" "%HERE%..\play\replay_step.cpp" "%HERE%..\play\replay_ids.cpp" ^
  "%HERE%..\ids\uuid.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_replay_step.exe" || exit /b 1
"%OUT%\test_replay_step.exe" || exit /b 1
echo == items in the save by UUID: OHIT and OHEQ through the extension area
python "%HERE%extract_ports.py" "%HERE%..\items\items_walks.cpp" "%OUT%\stageentry_ports.inc" sub_82224DD0 || exit /b 1
%CXX% /DHOD_PORT_TEST /I "%OUT%" "%HERE%test_items_save.cpp" "%HERE%..\items\items_save.cpp" "%HERE%..\items\items.cpp" "%HERE%..\items\items_mastery.cpp" ^
  "%HERE%..\items\items_inv.cpp" "%HERE%..\ports\savefile.cpp" "%HERE%..\texts.cpp" "%HERE%..\ports\save_meta.cpp" "%HERE%..\ids\uuid.cpp" ^
  "%HERE%..\ports\save_record.cpp" "%HERE%..\chars\rows.cpp" "%HERE%..\chars\rows_save.cpp" "%HERE%..\chars\chars.cpp" ^
  "%HERE%..\ids\json_min.cpp" "%HERE%..\ids\registry.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_items_save.exe" || exit /b 1
"%OUT%\test_items_save.exe" "%HERE%mods2_save_old_ids.json" "%HERE%mods2_save_new_ids.json" || exit /b 1
echo == characters by UUID: the character table as a roster (1000 installed, run ids kept over rebuilds, records set aside)
%CXX% /DHOD_PORT_TEST "%HERE%test_chars.cpp" "%HERE%..\chars\chars.cpp" "%HERE%..\ids\uuid.cpp" ^
  "%HERE%..\ids\json_min.cpp" "%HERE%..\ids\registry.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_chars.exe" || exit /b 1
"%OUT%\test_chars.exe" || exit /b 1
echo == characters: the table builder's copy-port against the original (official and one-def packages), 2 and 100 defs in one package
%CXX% /DHOD_PORT_TEST "%HERE%test_char_table.cpp" "%HERE%..\ports\char_table.cpp" "%HERE%..\chars\charpack.cpp" ^
  "%HERE%..\ids\uuid.cpp" "%HERE%..\ids\json_min.cpp" "%HERE%..\ids\registry.cpp" /Fo"%OUT%\\" ^
  /Fe"%OUT%\test_char_table.exe" || exit /b 1
"%OUT%\test_char_table.exe" || exit /b 1
echo == characters: what a non-official character may equip, by its "equips" declaration
%CXX% /DHOD_PORT_TEST "%HERE%test_char_equip.cpp" "%HERE%..\chars\equip.cpp" "%HERE%..\chars\chars.cpp" ^
  "%HERE%..\ids\uuid.cpp" "%HERE%..\ids\json_min.cpp" "%HERE%..\ids\registry.cpp" /Fo"%OUT%\\" ^
  /Fe"%OUT%\test_char_equip.exe" || exit /b 1
"%OUT%\test_char_equip.exe" || exit /b 1
echo == characters: what "game_characters" adds for the game's own characters (items, kinds, equipment rows)
%CXX% /DHOD_PORT_TEST "%HERE%test_game_chars.cpp" "%HERE%..\chars\equip.cpp" "%HERE%..\chars\chars.cpp" ^
  "%HERE%..\ids\uuid.cpp" "%HERE%..\ids\json_min.cpp" "%HERE%..\ids\registry.cpp" /Fo"%OUT%\\" ^
  /Fe"%OUT%\test_game_chars.exe" || exit /b 1
"%OUT%\test_game_chars.exe" || exit /b 1
echo == characters: weapon art by a "weapon_sprites" declaration, the art loader's copy-port against the original
%CXX% /DHOD_PORT_TEST "%HERE%test_wsprites.cpp" "%HERE%..\chars\wsprites.cpp" "%HERE%..\ports\weapon_art.cpp" ^
  "%HERE%..\items\weapon_files.cpp" "%HERE%..\items\itemtable.cpp" "%HERE%..\items\items.cpp" ^
  "%HERE%..\chars\looks.cpp" "%HERE%..\chars\looks_stage.cpp" "%HERE%..\chars\notinstalled.cpp" "%HERE%..\chars\chars.cpp" "%HERE%..\ids\uuid.cpp" "%HERE%..\ids\json_min.cpp" "%HERE%..\ids\registry.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_wsprites.exe" || exit /b 1
"%OUT%\test_wsprites.exe" || exit /b 1
echo == items: a format 2 weapon's own .opd files or a game weapon's art (weapon_files.h), through the art loader's and path builder's ports
%CXX% /DHOD_PORT_TEST "%HERE%test_weapon_files.cpp" "%HERE%..\chars\wsprites.cpp" "%HERE%..\ports\weapon_art.cpp" ^
  "%HERE%..\items\weapon_files.cpp" "%HERE%..\items\itemtable.cpp" "%HERE%..\items\items.cpp" ^
  "%HERE%..\chars\looks.cpp" "%HERE%..\chars\looks_stage.cpp" "%HERE%..\chars\notinstalled.cpp" "%HERE%..\chars\chars.cpp" "%HERE%..\ids\uuid.cpp" "%HERE%..\ids\json_min.cpp" "%HERE%..\ids\registry.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_weapon_files.exe" || exit /b 1
"%OUT%\test_weapon_files.exe" || exit /b 1
echo == characters: can_kick, the player modules' TryJumpKick ports against the originals (T-recomp-fork-cankick-port)
%CXX% /DHOD_PORT_TEST "%HERE%test_cankick.cpp" ^
  "%HERE%..\chars\cankick\dllalucard.cpp" "%HERE%..\chars\cankick\dllaxearmor.cpp" "%HERE%..\chars\cankick\dllcharlotte.cpp" "%HERE%..\chars\cankick\dllfuma.cpp" ^
  "%HERE%..\chars\cankick\dlljonathan.cpp" "%HERE%..\chars\cankick\dlljulius.cpp" "%HERE%..\chars\cankick\dllmaria.cpp" "%HERE%..\chars\cankick\dllrichter.cpp" ^
  "%HERE%..\chars\cankick\dllshanoa.cpp" "%HERE%..\chars\cankick\dllsimon.cpp" "%HERE%..\chars\cankick\dllsoma.cpp" "%HERE%..\chars\cankick\dllyoko.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_cankick.exe" || exit /b 1
"%OUT%\test_cankick.exe" || exit /b 1
echo == attack_speed: the weapon swing, the game's own functions, hits at every speed (B-fork-attack-speed-whip-never-hits), its clip (hod.weapon_clip)
del "%OUT%\test_weaponswing_cut.inc" 2>nul
for %%F in (behaviour_attacking behaviour_hold_due behaviour_body_rate behaviour_swing_clip behaviour_swing_start behaviour_swing_rate) do (
  python "%HERE%extract_fn.py" "%HERE%..\behaviour\proxy\hodproxy\features.h" "%OUT%\test_weaponswing_part.inc" %%F || exit /b 1
  type "%OUT%\test_weaponswing_part.inc" >> "%OUT%\test_weaponswing_cut.inc"
)
%CXX% /I "%OUT%" "%HERE%test_weaponswing.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_weaponswing.exe" || exit /b 1
"%OUT%\test_weaponswing.exe" || exit /b 1
echo == attack_speed: the first frame a motion holds, the game's own update, hold and draw in their order (B-fork-attack-speed-alucard-charged-freeze)
del "%OUT%\test_bodyhold_cut.inc" 2>nul
for %%F in (behaviour_attacking behaviour_hold_due behaviour_body_rate) do (
  python "%HERE%extract_fn.py" "%HERE%..\behaviour\proxy\hodproxy\features.h" "%OUT%\test_bodyhold_part.inc" %%F || exit /b 1
  type "%OUT%\test_bodyhold_part.inc" >> "%OUT%\test_bodyhold_cut.inc"
)
%CXX% /I "%OUT%" "%HERE%test_bodyhold.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_bodyhold.exe" || exit /b 1
"%OUT%\test_bodyhold.exe" || exit /b 1
echo == after-images and the other copies of the body: the picture it had, a mod's frame, row, tint, hide and palette_of (B-fork-after-image-ignores-body-override, B-fork-body-copies-ignore-body-override)
del "%OUT%\test_afterimage_cut.inc" 2>nul
for %%F in (behaviour_body_frames behaviour_body_frame_drawn behaviour_body_shown behaviour_body_pal_draw behaviour_trail_newest behaviour_after_image behaviour_after_image_step behaviour_shown_draw behaviour_copy_here behaviour_copy_shown behaviour_copy_player behaviour_sheet_draw behaviour_copy_moment behaviour_frame_draw) do (
  python "%HERE%extract_fn.py" "%HERE%..\behaviour\proxy\hodproxy\features.h" "%OUT%\test_afterimage_part.inc" %%F || exit /b 1
  type "%OUT%\test_afterimage_part.inc" >> "%OUT%\test_afterimage_cut.inc"
)
python "%HERE%extract_fn.py" "%HERE%..\behaviour\proxy\hodproxy\behaviour\bh_rules.h" "%OUT%\test_afterimage_bh.inc" body_tint_apply || exit /b 1
python "%HERE%extract_fn.py" "%HERE%..\behaviour\proxy\hodproxy\behaviour\bh_events.h" "%OUT%\test_afterimage_bh2.inc" body_pal_pick || exit /b 1
python "%HERE%extract_fn.py" "%HERE%..\behaviour\proxy\hodproxy\features.h" "%OUT%\test_afterimage_copy.inc" behaviour_copy_draw || exit /b 1
%CXX% /I "%OUT%" "%HERE%test_afterimage.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_afterimage.exe" || exit /b 1
"%OUT%\test_afterimage.exe" || exit /b 1
echo == characters: mechanic groups, the state Charlotte's air charge lands in: the port against the original (T-charmods-mix-mechanics)
%CXX% /DHOD_PORT_TEST "%HERE%test_mech.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_mech.exe" || exit /b 1
"%OUT%\test_mech.exe" || exit /b 1
echo == char modules: tags, names, cues, tag clashes (OPENHOD_CHAR_MODULES.md)
%CXX% "%HERE%test_char_modules.cpp" "%HERE%..\chars\modules.cpp" "%HERE%..\ids\uuid.cpp" /Fo"%OUT%\\" ^
  /Fe"%OUT%\test_char_modules.exe" || exit /b 1
"%OUT%\test_char_modules.exe" || exit /b 1
echo == char modules E-3: Shanoa / Fuma weapon index ports (value per character, image check, ports against the originals), Shanoa's own module with mods' weapons
%CXX% /DHOD_PORT_TEST "%HERE%test_charmod_ports.cpp" "%HERE%..\chars\shanoa\dllshanoa.cpp" "%HERE%..\chars\modules.cpp" "%HERE%..\ids\uuid.cpp" /Fo"%OUT%\\" ^
  /Fe"%OUT%\test_charmod_ports.exe" || exit /b 1
"%OUT%\test_charmod_ports.exe" || exit /b 1
echo == characters: their save rows by UUID (OHCR) in row blocks, old saves' seat rows 12-15, the selected character by UUID, a second launch (Restart)
%CXX% /DHOD_PORT_TEST "%HERE%test_char_rows.cpp" "%HERE%..\chars\rows.cpp" "%HERE%..\chars\rows_save.cpp" ^
  "%HERE%..\chars\table_build.cpp" "%HERE%..\chars\modules.cpp" "%HERE%..\chars\select.cpp" "%HERE%..\texts.cpp" ^
  "%HERE%..\chars\chars.cpp" "%HERE%..\ports\savefile.cpp" "%HERE%..\ports\save_meta.cpp" "%HERE%..\ids\uuid.cpp" ^
  "%HERE%..\ids\json_min.cpp" "%HERE%..\ids\registry.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_char_rows.exe" || exit /b 1
"%OUT%\test_char_rows.exe" || exit /b 1
echo == characters: an equipped item whose mod is off stays with its skill set and slot group
%CXX% /DHOD_PORT_TEST "%HERE%test_equip_kept.cpp" "%HERE%..\chars\rows.cpp" "%HERE%..\chars\sets.cpp" "%HERE%..\chars\groups.cpp" ^
  "%HERE%..\ids\uuid.cpp" "%HERE%..\ids\json_min.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_equip_kept.exe" || exit /b 1
"%OUT%\test_equip_kept.exe" || exit /b 1
echo == characters: the current character wide (chars/current.h): the copy-ports against the generated originals (phase 1)
%CXX% /DHOD_PORT_TEST "%HERE%test_chars_wide.cpp" "%HERE%..\ports\chars_wide_gen.cpp" "%HERE%..\ports\chapter_unlocks.cpp" ^
  "%HERE%..\chars\looks.cpp" "%HERE%..\chars\looks_net.cpp" "%HERE%..\ids\uuid.cpp" "%HERE%..\ids\json_min.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_chars_wide.exe" || exit /b 1
"%OUT%\test_chars_wide.exe" || exit /b 1
echo == chapters past 255: the game's one-byte chapter numbers and stage positions kept whole (chars/current.h kChapter / kStage; wide_sites.py CHAPTER_SITES)
python "%HERE%extract_ports.py" "%HERE%..\ports\chapters_gen.cpp" "%OUT%\form_ports.inc" sub_824033C8 || exit /b 1
%CXX% /DHOD_PORT_TEST /I "%OUT%" "%HERE%test_chapters_wide.cpp" "%HERE%..\ports\chars_wide_gen.cpp" "%HERE%..\ports\chapter_unlocks.cpp" "%HERE%..\survivalarena.cpp" ^
  "%HERE%..\chars\looks.cpp" "%HERE%..\chars\looks_net.cpp" "%HERE%..\ids\uuid.cpp" "%HERE%..\ids\json_min.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_chapters_wide.exe" || exit /b 1
"%OUT%\test_chapters_wide.exe" || exit /b 1
echo == characters: a mod character's mastery earned and read back (items_walks.cpp's own ports of the award, the level and the bar)
python "%HERE%extract_ports.py" "%HERE%..\items\items_walks.cpp" "%OUT%\mastery_ports.inc" ^
  openhod_items_sub_8245D008 sub_823CA6D8 sub_823E5050 || exit /b 1
%CXX% /DHOD_PORT_TEST /I "%OUT%" "%HERE%test_mastery_wide.cpp" "%HERE%..\items\items_shots.cpp" "%HERE%..\items\items_mastery.cpp" "%HERE%..\items\items_inv.cpp" ^
  "%HERE%..\items\items.cpp" "%HERE%..\ids\uuid.cpp" "%HERE%..\ids\json_min.cpp" "%HERE%..\ids\registry.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_mastery_wide.exe" || exit /b 1
"%OUT%\test_mastery_wide.exe" || exit /b 1
echo == characters: 400 mod characters selected, saved and read back by a second session with another install order; a lobby with a PC in the first order
%CXX% /DHOD_PORT_TEST "%HERE%test_chars_unlimited.cpp" "%HERE%..\chars\notinstalled.cpp" "%HERE%..\chars\looks.cpp" "%HERE%..\chars\looks_net.cpp" "%HERE%..\chars\chars.cpp" "%HERE%..\chars\rows.cpp" "%HERE%..\chars\rows_save.cpp" ^
  "%HERE%..\chars\table_build.cpp" "%HERE%..\chars\modules.cpp" "%HERE%..\chars\select.cpp" "%HERE%..\texts.cpp" "%HERE%..\ports\savefile.cpp" "%HERE%..\ports\save_meta.cpp" "%HERE%..\ports\chars_wide_gen.cpp" ^
  "%HERE%..\ports\chapter_unlocks.cpp" "%HERE%..\..\online\game\idsync.cpp" "%HERE%..\items\items.cpp" "%HERE%..\ids\uuid.cpp" ^
  "%HERE%..\ids\json_min.cpp" "%HERE%..\ids\registry.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_chars_unlimited.exe" || exit /b 1
"%OUT%\test_chars_unlimited.exe" 1 "%OUT%\test_chars_unlimited.sav" || exit /b 1
"%OUT%\test_chars_unlimited.exe" 2 "%OUT%\test_chars_unlimited.sav" || exit /b 1
echo == characters online: another player's character that isn't installed here gets a stand-in (chars\notinstalled.h)
%CXX% "%HERE%test_notinstalled.cpp" "%HERE%..\chars\notinstalled.cpp" "%HERE%..\chars\notinstalled_pair.cpp" "%HERE%..\chars\chars.cpp" "%HERE%..\ids\uuid.cpp" "%HERE%..\ids\json_min.cpp" ^
  "%HERE%..\ids\registry.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_notinstalled.exe" || exit /b 1
"%OUT%\test_notinstalled.exe" || exit /b 1
echo == characters online: what a character that isn't installed here gets, on the host and on a guest (online\game\idsync_game.cpp)
%CXX% /DHOD_PORT_TEST "%HERE%test_pick_answer.cpp" "%HERE%..\chars\notinstalled.cpp" "%HERE%..\..\online\game\idsync_game.cpp" "%HERE%..\texts.cpp" "%HERE%..\..\online\game\idsync.cpp" ^
  "%HERE%..\chars\chars.cpp" "%HERE%..\items\items.cpp" "%HERE%..\ids\uuid.cpp" "%HERE%..\ids\json_min.cpp" ^
  "%HERE%..\ids\registry.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_pick_answer.exe" || exit /b 1
"%OUT%\test_pick_answer.exe" || exit /b 1
echo == characters: the coverage guard (every reader/writer of the current character ported or allowed; needs a generated tree)
python "%HERE%test_row_flow.py" || exit /b 1
python "%HERE%check_chapters_wide.py" || exit /b 1
if exist "%REPO%generated\default\harmonyrecomp_init.cpp" (
  python "%HERE%check_chapters_wide.py" "%REPO%generated\default" || exit /b 1
  python "%HERE%check_chars_wide.py" "%REPO%generated\default" || exit /b 1
) else echo SKIPPED: the coverage guard did not run: no generated tree
echo == the save's numbered arrays: every access by an item, chapter or record number is ported (save_flow.py; needs a generated tree)
python "%HERE%check_save_arrays.py" --selftest || exit /b 1
if exist "%REPO%generated\default\harmonyrecomp_init.cpp" (
  python "%HERE%check_save_arrays.py" "%REPO%generated\default" || exit /b 1
) else echo SKIPPED: the save arrays guard did not run: no generated tree
echo == characters: skill sets (layouts, the switch on a fake Loadout, OHSK, the chord in the pad filter)
rem @alone
%CXX% /DHOD_PORT_TEST "%HERE%test_skill_sets.cpp" "%HERE%..\chars\sets.cpp" "%HERE%..\ids\uuid.cpp" ^
  "%HERE%..\ids\json_min.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_skill_sets.exe" || exit /b 1
"%OUT%\test_skill_sets.exe" || exit /b 1
echo == characters: extra slot groups (layouts, hosts, the ring rotation on a fake slot, copies, OHGR)
%CXX% /DHOD_PORT_TEST "%HERE%test_slot_groups.cpp" "%HERE%..\chars\groups.cpp" "%HERE%..\ids\uuid.cpp" ^
  "%HERE%..\ids\json_min.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_slot_groups.exe" || exit /b 1
"%OUT%\test_slot_groups.exe" || exit /b 1
echo == the Martial Arts page past 5 arts: the 5-row window (scroll at the edges, wrap at the list's ends, n ^<= 5 unchanged)
%CXX% /DHOD_PORT_TEST "%HERE%test_martial.cpp" "%HERE%..\items\martial.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_martial.exe" || exit /b 1
"%OUT%\test_martial.exe" || exit /b 1
echo == weapon category pages: stock pages as the game, the mods' categories after them, a weapon's menu category, the hand rows
%CXX% /DHOD_PORT_TEST "%HERE%test_wcat.cpp" "%HERE%..\items\wcat.cpp" "%HERE%..\items\items.cpp" "%HERE%..\ids\uuid.cpp" ^
  "%HERE%..\ids\json_min.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_wcat.exe" || exit /b 1
"%OUT%\test_wcat.exe" || exit /b 1
echo == weapon category pages past the save's page byte: 300 categories in the menu's own functions, opened again, saved, mods off and on
python "%HERE%extract_ports.py" "%HERE%..\ports\chars_wide_gen.cpp" "%OUT%\wcat_menu_ports.inc" sub_823EB730 sub_823EF520 || exit /b 1
%CXX% /DHOD_PORT_TEST /I "%OUT%" "%HERE%test_wcat_menu.cpp" "%HERE%..\items\wcat.cpp" "%HERE%..\items\wcat_game.cpp" "%HERE%..\items\items.cpp" ^
  "%HERE%..\chars\chars.cpp" "%HERE%..\ids\uuid.cpp" "%HERE%..\ids\json_min.cpp" "%HERE%..\ids\registry.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_wcat_menu.exe" /link "%SDK%\lib\rexbase.lib" || exit /b 1
"%OUT%\test_wcat_menu.exe" || exit /b 1
echo == mods' weapons on Shanoa: a glyph or a plain weapon, by "glyph" or by the weapon's row
%CXX% /DHOD_PORT_TEST "%HERE%test_glyphw.cpp" "%HERE%..\items\glyphw.cpp" "%HERE%..\items\glyphw_game.cpp" ^
  "%HERE%..\items\items.cpp" "%HERE%..\ids\uuid.cpp" "%HERE%..\ids\json_min.cpp" "%HERE%..\ids\registry.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_glyphw.exe" || exit /b 1
"%OUT%\test_glyphw.exe" || exit /b 1
echo == chapters 33 and up: the accessors, A and B against the game's originals, the save's extension area, CHUU, the BGM menu, the stage list, the stage start's Survival arena
%CXX% /DHOD_PORT_TEST "%HERE%test_chapters.cpp" "%HERE%..\chars\looks_net.cpp" "%HERE%..\ports\chapters.cpp" "%HERE%..\ports\savefile.cpp" "%HERE%..\texts.cpp" "%HERE%..\ports\save_meta.cpp" ^
  "%HERE%..\ports\chapters_gen.cpp" "%HERE%..\ports\loading_page.cpp" "%HERE%..\ports\chapter_unlocks.cpp" "%HERE%..\ports\filetable.cpp" "%HERE%..\ports\guestroom.cpp" "%HERE%..\ports\stagelist.cpp" "%HERE%..\survivalarena.cpp" "%HERE%..\ids\uuid.cpp" "%HERE%..\ids\json_min.cpp" "%HERE%..\ids\registry.cpp" ^
  "%HERE%..\chars\looks.cpp" "%HERE%..\chars\looks_stage.cpp" "%HERE%..\chars\notinstalled.cpp" "%HERE%..\ports\chapter_music.cpp" "%HERE%..\musiczones.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_chapters.exe" || exit /b 1
"%OUT%\test_chapters.exe" || exit /b 1
echo == collision: the cell read's and the four probes' ports against the game's originals and the proxy's ports
%CXX% "%HERE%test_collision.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_collision.exe" || exit /b 1
"%OUT%\test_collision.exe" || exit /b 1
echo == guest offset: hodsnd::host and collshapes GA add the build's offset from 0xE0000000 up (0, 0x1000, stock), cue_in_banks names its failing step
%CXX% "%HERE%test_guest_offset.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_guest_offset.exe" || exit /b 1
"%OUT%\test_guest_offset.exe" || exit /b 1
%CXX% /UREX_PHYSICAL_OFFSET_IN_CODE /DREX_PHYSICAL_OFFSET_IN_CODE=1 "%HERE%test_guest_offset.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_guest_offset1.exe" || exit /b 1
"%OUT%\test_guest_offset1.exe" || exit /b 1
%CXX% /DHOD_STOCK "%HERE%test_guest_offset.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_guest_offset_stock.exe" || exit /b 1
"%OUT%\test_guest_offset_stock.exe" || exit /b 1
echo == collision: the redirect list and the copy-ports are current (needs a generated tree: skipped without one)
if not defined GENTREE echo skipped: no current generated tree
if defined GENTREE (
  python "%HERE%..\gen_collision.py" check "%REPO%generated\default" || exit /b 1
)
echo == collision: the copy-ports against the game's originals
%CXX% "%HERE%test_collision_copies.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_collision_copies.exe" || exit /b 1
"%OUT%\test_collision_copies.exe" || exit /b 1
echo == bestiary: the Compendium table and its ports against the game's originals
if defined GENTREE (
  python "%HERE%..\ports\gen_copyport.py" check "%REPO%generated\default" || exit /b 1
)
python "%HERE%extract_ports.py" "%HERE%..\ports\chars_wide_gen.cpp" "%OUT%\compendium_entry_port.inc" sub_823F7700 || exit /b 1
%CXX% /DHOD_PORT_TEST /DHOD_BESTIARY_NO_REGISTRY /I "%OUT%" "%HERE%test_bestiary.cpp" "%HERE%..\ports\bestiary_ports.cpp" ^
  "%HERE%..\ports\compendium_page.cpp" "%HERE%..\bestiary.cpp" "%HERE%..\items\items.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_bestiary.exe" || exit /b 1
"%OUT%\test_bestiary.exe" || exit /b 1
%CXX% /DHOD_PORT_TEST /DHOD_BESTIARY_NO_REGISTRY "%HERE%test_bestiary_save.cpp" "%HERE%..\ports\bestiary_save.cpp" ^
  "%HERE%..\ports\savefile.cpp" "%HERE%..\texts.cpp" "%HERE%..\ports\save_meta.cpp" "%HERE%..\bestiary.cpp" "%HERE%..\ids\uuid.cpp" ^
  "%HERE%..\ids\json_min.cpp" "%HERE%..\ids\registry.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_bestiary_save.exe" || exit /b 1
"%OUT%\test_bestiary_save.exe" || exit /b 1
echo == the death of a stage's first enemy (net id 0) reaches the other PCs, a controller's doesn't (B-fork-first-enemy-death-not-sent)
%CXX% /DHOD_PORT_TEST /DHOD_BESTIARY_NO_REGISTRY "%HERE%test_first_enemy.cpp" "%HERE%..\ports\bestiary_ports.cpp" ^
  "%HERE%..\bestiary.cpp" "%HERE%..\items\items.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_first_enemy.exe" || exit /b 1
"%OUT%\test_first_enemy.exe" || exit /b 1
echo == an enemy's death before its pictures are loaded: a part without a frame has no pieces, a model that loads isn't touched, else as the game's originals (partframe.cpp)
%CXX% /DHOD_PORT_TEST "%HERE%test_partframe.cpp" "%HERE%..\ports\partframe.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_partframe.exe" || exit /b 1
"%OUT%\test_partframe.exe" || exit /b 1
echo == the drops format 2 mods give an enemy, on its Compendium page (compendium_drops.h), drawn by the game's own code
%CXX% /DHOD_PORT_TEST /DHOD_BESTIARY_NO_REGISTRY "%HERE%test_compendium_drops.cpp" "%HERE%..\ports\compendium_drops.cpp" ^
  "%HERE%..\ports\compendium_page.cpp" "%HERE%..\bestiary.cpp" "%HERE%..\items\items.cpp" "%HERE%..\items\loot.cpp" ^
  "%HERE%..\items\itemtable.cpp" "%HERE%..\ids\uuid.cpp" "%HERE%..\ids\json_min.cpp" "%HERE%..\ids\registry.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_compendium_drops.exe" || exit /b 1
"%OUT%\test_compendium_drops.exe" || exit /b 1
echo == the save's meta chunk OHMT: the codec, the early read, the writer, last chapter and selected character (step 7 per module: test_items_save, test_chapters, test_bestiary_save)
%CXX% /DHOD_PORT_TEST "%HERE%test_save_meta.cpp" "%HERE%..\ports\save_meta.cpp" "%HERE%..\ports\savefile.cpp" "%HERE%..\texts.cpp" ^
  "%HERE%..\ids\uuid.cpp" "%HERE%..\ids\json_min.cpp" "%HERE%..\ids\registry.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_save_meta.exe" || exit /b 1
"%OUT%\test_save_meta.exe" || exit /b 1
%CXX% /DHOD_BESTIARY_SEEN_CORE_ONLY "%HERE%test_bestiary_seen.cpp" "%HERE%..\bestiary_seen.cpp" ^
  "%HERE%..\api\model\model.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_bestiary_seen.exe" || exit /b 1
"%OUT%\test_bestiary_seen.exe" || exit /b 1
echo == stage-time: a chapter's own time limit (the table, the starting stage; the copy-port is checked with the others above)
%CXX% /DHOD_PORT_TEST "%HERE%test_stagetime.cpp" "%HERE%..\stagetime.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_stagetime.exe" || exit /b 1
"%OUT%\test_stagetime.exe" || exit /b 1
echo == music zones in source: the table, the zone check, the switch and updater's copy-ports against the originals
%CXX% /DHOD_PORT_TEST "%HERE%test_musiczones.cpp" "%HERE%..\musiczones.cpp" "%HERE%..\ports\musiczones_ports.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_musiczones.exe" || exit /b 1
"%OUT%\test_musiczones.exe" || exit /b 1
echo == the main menu without Leaderboards, Storage Device and Download Content against the game's own menu
%CXX% /DHOD_PORT_TEST "%HERE%test_mainmenu.cpp" "%HERE%..\ports\mainmenu.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_mainmenu.exe" || exit /b 1
"%OUT%\test_mainmenu.exe" || exit /b 1
echo == the START menu's rows against the game's own menu, five rows, a guest's grey row; Quit Stage's request and wire
%CXX% /DHOD_PORT_TEST "%HERE%test_sysmenu.cpp" "%HERE%..\ports\sysmenu.cpp" "%HERE%..\textkeys.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_sysmenu.exe" || exit /b 1
"%OUT%\test_sysmenu.exe" || exit /b 1
%CXX% "%HERE%test_quitstage.cpp" "%HERE%..\quitstage\quitstage.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_quitstage.exe" || exit /b 1
"%OUT%\test_quitstage.exe" || exit /b 1
echo == the stage goes on when every player is a skeleton: the ports against the game's originals, the rule on
%CXX% /DHOD_PORT_TEST "%HERE%test_skeletons.cpp" "%HERE%..\skeletons\skeletons.cpp" "%HERE%..\skeletons\skeletons_ports.cpp" ^
  "%HERE%..\stagetime.cpp" "%HERE%..\quitstage\quitstage.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_skeletons.exe" || exit /b 1
"%OUT%\test_skeletons.exe" || exit /b 1
echo == a chapter that leads into another: the kind file, the level's and the script's choice, only after a clear
%CXX% "%HERE%test_nextchapter.cpp" "%HERE%..\nextchapter\nextchapter.cpp" "%HERE%..\ids\uuid.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_nextchapter.exe" || exit /b 1
"%OUT%\test_nextchapter.exe" || exit /b 1
echo == another app in front on a phone: when the game stands still, the wait and what stops and goes on around it
%CXX% "%HERE%test_away.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_away.exe" || exit /b 1
"%OUT%\test_away.exe" || exit /b 1
%CXX% "%HERE%..\..\tests\test_title_update.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_title_update.exe" || exit /b 1
"%OUT%\test_title_update.exe" || exit /b 1
%CXX% "%HERE%test_startpicture.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_startpicture.exe" || exit /b 1
"%OUT%\test_startpicture.exe" || exit /b 1
echo == text keys: the mod text table's file, answers by language, cut strings, the ids-with-no-string notes
%CXX% /DHOD_PORT_TEST "%HERE%test_textkeys.cpp" "%HERE%..\textkeys.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_textkeys.exe" || exit /b 1
"%OUT%\test_textkeys.exe" || exit /b 1
echo == OpenHoD's own texts: six languages, the fonts' letters, room for each, no English text outside the table
%CXX% /DHOD_PORT_TEST "%HERE%test_texts.cpp" "%HERE%..\texts.cpp" "%HERE%..\textkeys.cpp" "%HERE%..\chars\palette_page.cpp" ^
  "%HERE%..\chars\palette_name.cpp" "%HERE%..\chars\palette_pixels.cpp" "%HERE%..\chars\palette_files.cpp" "%HERE%..\chars\palette_rows.cpp" ^
  "%HERE%..\chars\palette_edit.cpp" "%HERE%..\chars\palette.cpp" "%HERE%..\ids\uuid.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_texts.exe" || exit /b 1
"%OUT%\test_texts.exe" "%HERE%..\.." || exit /b 1
echo == what the player reads about the graphics driver, a start with none too (src/driver_notice.h)
%CXX% "%HERE%test_driver_notice.cpp" "%HERE%..\texts.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_driver_notice.exe" || exit /b 1
"%OUT%\test_driver_notice.exe" || exit /b 1
echo == text banks: the lookup and the Compendium list's copy-ports against the originals, packages 64-255
%CXX% /DHOD_PORT_TEST "%HERE%test_textbanks.cpp" "%HERE%..\ports\textbank_ports.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_textbanks.exe" || exit /b 1
"%OUT%\test_textbanks.exe" || exit /b 1
echo == packages: any number (names, text banks, the stage and music lists), against the originals
%CXX% /DHOD_PORT_TEST "%HERE%test_packages.cpp" "%HERE%..\ports\packages.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_packages.exe" || exit /b 1
"%OUT%\test_packages.exe" || exit /b 1
echo == item texts: an item's name and description ids against the originals, every kind, packages 0-255
python "%HERE%extract_ports.py" "%HERE%..\items\items_walks.cpp" "%OUT%\item_text_ports.inc" openhod_items_sub_823C8D50 openhod_items_sub_823C90C0 || exit /b 1
%CXX% /DHOD_PORT_TEST /I "%OUT%" "%HERE%test_item_text.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_item_text.exe" || exit /b 1
"%OUT%\test_item_text.exe" || exit /b 1
echo == layer tile maps: the reader, the page composer (HoD Tools' vectors), the ring
%CXX% "%HERE%test_tilemap.cpp" "%HERE%..\tilemap.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_tilemap.exe" || exit /b 1
"%OUT%\test_tilemap.exe" || exit /b 1
echo == layer tile maps: where the pages are drawn, against the game's own layer draw and mesh builder
rem (tilemap_game.cpp is included by the test; the file system parts need the runtime's libraries, as the F3 test)
%CXX% /DHOD_PORT_TEST "%HERE%test_tilemap_draw.cpp" "%HERE%..\tilemap.cpp" "%SDK%\lib\cmake\rexglue\rexglue_host_alloc_stub.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_tilemap_draw.exe" /link "%SDK%\lib\rexbase.lib" || exit /b 1
"%OUT%\test_tilemap_draw.exe" || exit /b 1
echo == characters: looks (openhod_looks.json, the saved choice OHLK, the replay's override, members and players)
%CXX% /DHOD_PORT_TEST "%HERE%test_looks.cpp" "%HERE%..\chars\looks.cpp" "%HERE%..\ids\uuid.cpp" ^
  "%HERE%..\ids\json_min.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_looks.exe" || exit /b 1
"%OUT%\test_looks.exe" || exit /b 1
echo == custom palettes: the content UUID, the save chunk OHPL, the message and its checks, what others sent
%CXX% "%HERE%test_palette.cpp" "%HERE%..\chars\palette.cpp" "%HERE%..\ids\uuid.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_palette.exe" || exit /b 1
"%OUT%\test_palette.exe" || exit /b 1
echo == custom palettes: the page's logic (colors, sliders, undo, the cursor, the blinking color)
%CXX% "%HERE%test_palette_edit.cpp" "%HERE%..\chars\palette_edit.cpp" "%HERE%..\chars\palette.cpp" "%HERE%..\ids\uuid.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_palette_edit.exe" || exit /b 1
"%OUT%\test_palette_edit.exe" || exit /b 1
echo == custom palettes: the page as drawn (the sketch's places, gradients, values, the sprite's whole-pixel scale)
%CXX% "%HERE%test_palette_page.cpp" "%HERE%..\chars\palette_page.cpp" "%HERE%..\chars\palette_edit.cpp" "%HERE%..\chars\palette.cpp" ^
  "%HERE%..\chars\palette_name.cpp" "%HERE%..\chars\palette_pixels.cpp" "%HERE%..\chars\palette_files.cpp" "%HERE%..\chars\palette_rows.cpp" ^
  "%HERE%..\ids\uuid.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_palette_page.exe" || exit /b 1
"%OUT%\test_palette_page.exe" || exit /b 1
echo == custom palettes: a name typed with the letter grid
%CXX% "%HERE%test_palette_name.cpp" "%HERE%..\chars\palette_name.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_palette_name.exe" || exit /b 1
"%OUT%\test_palette_name.exe" || exit /b 1
echo == custom palettes: which color each pixel of a frame shows (pointing at the sprite)
%CXX% "%HERE%test_palette_pixels.cpp" "%HERE%..\chars\palette_pixels.cpp" "%HERE%..\chars\palette_files.cpp" "%HERE%..\chars\palette_rows.cpp" ^
  "%HERE%..\chars\palette.cpp" "%HERE%..\ids\uuid.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_palette_pixels.exe" || exit /b 1
"%OUT%\test_palette_pixels.exe" || exit /b 1
echo == custom palettes: the page in the game (fakes): hooks, open, draw, the preview texture, save, the yes/no windows, the draft
%CXX% /DHOD_PORT_TEST "%HERE%test_palette_page_game.cpp" "%HERE%..\ports\palette_page_game.cpp" "%HERE%..\chars\palette_page.cpp" ^
  "%HERE%..\chars\palette_edit.cpp" "%HERE%..\chars\palette.cpp" "%HERE%..\chars\palette_files.cpp" "%HERE%..\chars\palette_rows.cpp" ^
  "%HERE%..\chars\palette_hold.cpp" "%HERE%..\chars\palette_set.cpp" "%HERE%..\chars\looks.cpp" "%HERE%..\chars\looks_picker.cpp" ^
  "%HERE%..\chars\palette_name.cpp" "%HERE%..\chars\palette_pixels.cpp" "%HERE%..\textkeys.cpp" "%HERE%..\ids\uuid.cpp" "%HERE%..\ids\json_min.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_palette_page_game.exe" || exit /b 1
"%OUT%\test_palette_page_game.exe" || exit /b 1
echo == the lobby's invite entries: what is copied, the message window, one at a time, closed once
%CXX% /DHOD_PORT_TEST /I "%HERE%..\.." "%HERE%test_invite_game.cpp" "%HERE%..\ports\invite_game.cpp" "%HERE%..\..\online_page.cpp" ^
  "%HERE%..\texts.cpp" "%HERE%..\textkeys.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_invite_game.exe" || exit /b 1
"%OUT%\test_invite_game.exe" || exit /b 1
echo == no Xbox LIVE Party: the labels hidden after each draw, the one row's label and hand in the middle
%CXX% /DHOD_PORT_TEST "%HERE%test_no_live_party.cpp" "%HERE%..\ports\no_live_party.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_no_live_party.exe" || exit /b 1
"%OUT%\test_no_live_party.exe" || exit /b 1
echo == no box about the Xbox LIVE leaderboards after a stage: the page's own job, cleared, lost, left, a replay, online on
python "%HERE%extract_ports.py" "%HERE%..\ports\chars_wide_gen.cpp" "%OUT%\live_board_ports.inc" sub_8241FCF8 || exit /b 1
%CXX% /DHOD_PORT_TEST /I "%OUT%" "%HERE%test_no_live_board.cpp" "%HERE%..\ports\no_live_board.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_no_live_board.exe" || exit /b 1
"%OUT%\test_no_live_board.exe" || exit /b 1
echo == no Gamer Card in an online room: START opens nothing, the kick list as it was
%CXX% /DHOD_PORT_TEST "%HERE%test_no_live_card.cpp" "%HERE%..\ports\no_live_card.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_no_live_card.exe" || exit /b 1
"%OUT%\test_no_live_card.exe" || exit /b 1
echo == Join Lobby and Host Lobby: their words, no Custom Match, the rows' places, the page's own update
python "%HERE%extract_ports.py" "%HERE%..\ports\chapters_gen.cpp" "%OUT%\match_ports.inc" sub_8240CFD0 || exit /b 1
%CXX% /DHOD_PORT_TEST /I "%OUT%" "%HERE%test_match_page.cpp" "%HERE%..\ports\match_page.cpp" "%HERE%..\textkeys.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_match_page.exe" || exit /b 1
"%OUT%\test_match_page.exe" || exit /b 1
echo == Host Lobby's form: no Private Slots and no Country, the rows' places, what the button writes
python "%HERE%extract_ports.py" "%HERE%..\ports\chapters_gen.cpp" "%OUT%\form_rows_ports.inc" sub_82403560 sub_82403AF8 sub_824033C8 || exit /b 1
%CXX% /DHOD_PORT_TEST /I "%OUT%" "%HERE%test_host_form.cpp" "%HERE%..\ports\host_form.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_host_form.exe" || exit /b 1
"%OUT%\test_host_form.exe" || exit /b 1
echo == Host Lobby's form: the chapter's title under its number, one line or two
%CXX% /DHOD_PORT_TEST "%HERE%test_form_title.cpp" "%HERE%..\ports\form_title.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_form_title.exe" || exit /b 1
"%OUT%\test_form_title.exe" || exit /b 1
echo == custom palettes: the two files made from a character's body, texels, broken bodies
rem @alone
%CXX% "%HERE%test_palette_files.cpp" "%HERE%..\chars\palette_files.cpp" "%HERE%..\chars\palette_rows.cpp" "%HERE%..\chars\palette.cpp" "%HERE%..\ids\uuid.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_palette_files.exe" || exit /b 1
"%OUT%\test_palette_files.exe" || exit /b 1
echo == custom palettes as looks: the list, equal palettes, the saved choice, body paths, files in memory
%CXX% /DHOD_PORT_TEST "%HERE%test_palette_set.cpp" "%HERE%..\chars\palette_set.cpp" "%HERE%..\chars\palette.cpp" ^
  "%HERE%..\chars\looks.cpp" "%HERE%..\ids\uuid.cpp" "%HERE%..\ids\json_min.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_palette_set.exe" || exit /b 1
"%OUT%\test_palette_set.exe" || exit /b 1
echo == custom palettes: colors that come while the stage runs, written into the player's own loaded palette
%CXX% /DHOD_PORT_TEST "%HERE%test_palette_late.cpp" "%HERE%..\ports\palette_late_game.cpp" "%HERE%..\chars\palette.cpp" ^
  "%HERE%..\chars\palette_set.cpp" "%HERE%..\chars\looks.cpp" "%HERE%..\bus.cpp" "%HERE%..\hooks_gen.cpp" ^
  "%HERE%..\ids\uuid.cpp" "%HERE%..\ids\json_min.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_palette_late.exe" || exit /b 1
"%OUT%\test_palette_late.exe" || exit /b 1
echo == looks in the color picker: steps, rows in view, places on the screen, the taller panel, names that fit
%CXX% "%HERE%test_looks_picker.cpp" "%HERE%..\chars\looks_picker.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_looks_picker.exe" || exit /b 1
"%OUT%\test_looks_picker.exe" || exit /b 1
echo == a guest's lobby on a level this PC hasn't got: the host's number and the level's name
%CXX% /DHOD_PORT_TEST "%HERE%test_room_level.cpp" "%HERE%..\ports\room_level.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_room_level.exe" || exit /b 1
"%OUT%\test_room_level.exe" || exit /b 1
echo == looks on the players of a stage: the body's two ports against the game's originals, the look's path, who wears what
%CXX% /DHOD_PORT_TEST "%HERE%test_player_body.cpp" "%HERE%..\ports\player_body.cpp" ^
  "%HERE%..\chars\looks.cpp" "%HERE%..\chars\looks_stage.cpp" "%HERE%..\chars\notinstalled.cpp" "%HERE%..\ids\uuid.cpp" "%HERE%..\ids\json_min.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_player_body.exe" || exit /b 1
"%OUT%\test_player_body.exe" || exit /b 1
echo == level rules: the hand ports against the game's originals, the kind files, mirrors, boss rules, switch groups
%CXX% /DHOD_PORT_TEST /DHOD_LR_HAND_PORTS_ONLY "%HERE%test_levelrules.cpp" "%HERE%..\levelrules\levelrules.cpp" ^
  "%HERE%..\levelrules\levelrules_ports.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_levelrules.exe" || exit /b 1
"%OUT%\test_levelrules.exe" || exit /b 1
echo == the stage's play time: a mod character's seconds go to its own row, stock characters as the game's original
%CXX% /DHOD_PORT_TEST "%HERE%test_play_time.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_play_time.exe" || exit /b 1
"%OUT%\test_play_time.exe" || exit /b 1
echo == placements anywhere in a big level: the eight ports against the game's originals, the wide table
%CXX% /DHOD_PORT_TEST "%HERE%test_wideplace.cpp" "%HERE%..\wideplace\wideplace_ports.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_wideplace.exe" || exit /b 1
"%OUT%\test_wideplace.exe" || exit /b 1
echo == a stage start without the boss camera pan: the game's own pan code run to its end in one frame
%CXX% /DHOD_PORT_TEST "%HERE%test_intropan.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_intropan.exe" || exit /b 1
"%OUT%\test_intropan.exe" || exit /b 1
echo == boss rooms: the kind file, doors, bound enemies, the fight's states, the ends (fake game calls)
%CXX% /DHOD_PORT_TEST "%HERE%test_bossroom.cpp" "%HERE%..\bossroom\bossroom.cpp" "%HERE%..\levelrules\levelrules.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_bossroom.exe" || exit /b 1
"%OUT%\test_bossroom.exe" || exit /b 1
echo == level events: the clear request knows the mode (Survival) from the stage enter; the stage run's latches
%CXX% "%HERE%test_levelevents.cpp" "%HERE%..\levelevents\levelevents.cpp" "%HERE%..\levelevents\clear_request.cpp" ^
  "%HERE%..\api\json.cpp" "%HERE%..\api\model\model.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_levelevents.exe" || exit /b 1
"%OUT%\test_levelevents.exe" || exit /b 1
echo == level rules: patrol paths (enemy_paths), the proxy's rules in source
%CXX% /DHOD_PATHS_TEST "%HERE%test_paths.cpp" "%HERE%..\levelrules\paths.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_paths.exe" || exit /b 1
"%OUT%\test_paths.exe" || exit /b 1
echo == netpos: wide positions on the wire (the codec, then the ported senders and receivers)
%CXX% /DHOD_PORT_TEST "%HERE%test_netpos.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_netpos.exe" || exit /b 1
"%OUT%\test_netpos.exe" || exit /b 1
%CXX% /DHOD_PORT_TEST "%HERE%test_netpos_player.cpp" "%HERE%..\net\ports_player.cpp" "%HERE%..\chars\notinstalled.cpp" "%HERE%..\net\history.cpp" ^
  "%HERE%..\quitstage\quitstage.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_netpos_player.exe" || exit /b 1
"%OUT%\test_netpos_player.exe" || exit /b 1
echo == moveslots-net: the loadout message with u32 item ids (ports of the sender and receiver against the originals)
%CXX% /DHOD_PORT_TEST "%HERE%test_loadout_net.cpp" "%HERE%..\net\ports_loadout.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_loadout_net.exe" || exit /b 1
"%OUT%\test_loadout_net.exe" || exit /b 1
echo == the guardian soul and the damage points past the records' own fields (the writer's hook, the replay's port)
python "%HERE%cut_block.py" "%OUT%\records_spots.inc" sub_824626F0 "lha r11,18(r30)" "bl 0x82228d38" || exit /b 1
python "%HERE%cut_block.py" "%OUT%\records_soul.inc" sub_824626F0 loc_82463324 "bl 0x824504f0" || exit /b 1
python "%HERE%cut_block.py" "%OUT%\records_flag.inc" sub_824626F0 loc_82463500 "lwz r3,2340(r31)" || exit /b 1
python "%HERE%cut_block.py" "%OUT%\records_damage.inc" sub_824626F0 loc_82462C74 "bl 0x82454000" || exit /b 1
python "%HERE%cut_block.py" "%OUT%\records_heal.inc" sub_824626F0 loc_824628A4 "ble 0x824628d8" || exit /b 1
python "%HERE%cut_block.py" "%OUT%\records_most.inc" sub_824626F0 loc_82463270 "lwz r11,28(r30)" || exit /b 1
%CXX% /DHOD_PORT_TEST /I "%OUT%" "%HERE%test_records_wide.cpp" "%HERE%..\net\ports_records.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_records_wide.exe" || exit /b 1
"%OUT%\test_records_wide.exe" || exit /b 1
%CXX% /DHOD_PORT_TEST "%HERE%test_netpos_type10.cpp" "%HERE%..\net\ports_type10.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_netpos_type10.exe" || exit /b 1
"%OUT%\test_netpos_type10.exe" || exit /b 1
%CXX% /DHOD_PORT_TEST "%HERE%test_netpos_types11_16.cpp" "%HERE%..\net\ports_types11_16.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_netpos_types11_16.exe" || exit /b 1
"%OUT%\test_netpos_types11_16.exe" || exit /b 1
echo == netpos DLC: the official DLC bosses' own ports (OPENHOD_NETPOS_DESIGN.md section 5)
%CXX% /DHOD_PORT_TEST "%HERE%test_dlcnet_death_dokugan.cpp" "%HERE%..\net\dlc\dll_fcdeath.cpp" "%HERE%..\net\dlc\dll_fudokugan.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_dlcnet_death_dokugan.exe" || exit /b 1
"%OUT%\test_dlcnet_death_dokugan.exe" || exit /b 1
%CXX% /DHOD_PORT_TEST "%HERE%test_dlcnet_hop5.cpp" "%HERE%..\net\dlc\dll_fcbigbat.cpp" "%HERE%..\net\dlc\dll_fcmedusa.cpp" "%HERE%..\net\dlc\dll_fcmummy.cpp" "%HERE%..\net\dlc\dll_fcnomi.cpp" "%HERE%..\net\dlc\dll_fcfranc.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_dlcnet_hop5.exe" || exit /b 1
"%OUT%\test_dlcnet_hop5.exe" || exit /b 1
%CXX% /DHOD_PORT_TEST "%HERE%test_dlcnet_ryu_dracula.cpp" "%HERE%..\net\dlc\dll_ryukotsu.cpp" "%HERE%..\net\dlc\dll_fcdracula.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_dlcnet_ryu_dracula.exe" || exit /b 1
"%OUT%\test_dlcnet_ryu_dracula.exe" || exit /b 1
echo == F5: the hub with source hooks (HOD_FORK_HOST) and guest calls
python "%HERE%..\behaviour\gen_bh_hooks.py" --check || exit /b 1
%CXX% "%HERE%test_f5.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_f5.exe" || exit /b 1
"%OUT%\test_f5.exe" || exit /b 1
echo == F5: host characters by UUID (bh_charuuid.h: the engine's seats from run ids, ctrl bindings, shared images)
%CXX% "%HERE%test_charuuid.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_charuuid.exe" || exit /b 1
"%OUT%\test_charuuid.exe" || exit /b 1
echo == guest functions replaced for every caller, the exe and the module (guestfn.h; the SDK's own dispatcher)
python "%HERE%..\check_guestfn.py" || exit /b 1
%CXX% "%HERE%test_guestfn.cpp" "%HERE%..\guestfn.cpp" "%SDK%\lib\cmake\rexglue\rexglue_host_alloc_stub.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_guestfn.exe" /link "%SDK%\lib\rexkernel.lib" "%SDK%\lib\rexppc.lib" "%SDK%\lib\rexbase.lib" || exit /b 1
for %%D in ("%SDK%\bin\*.dll") do copy /y "%%D" "%OUT%\" >nul || exit /b 1
"%OUT%\test_guestfn.exe" || exit /b 1
echo == menu icons and labels per character (cardicon.h): 400 mod characters by UUID
%CXX% "%HERE%test_cardicon.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_cardicon.exe" || exit /b 1
"%OUT%\test_cardicon.exe" || exit /b 1
echo == hod.mod_characters with up to 1000 characters (bh_sound.h's own text in a Lua state)
set BHLUA=%HERE%..\behaviour\proxy\hodproxy\behaviour\lua
python "%HERE%extract_fn.py" "%HERE%..\behaviour\proxy\hodproxy\behaviour\bh_sound.h" "%OUT%\test_modchars_lua.inc" api_mod_characters || exit /b 1
if not exist "%OUT%\lua" mkdir "%OUT%\lua"
%CXX% /std:clatest /D_CRT_SECURE_NO_WARNINGS -w /c "%BHLUA%\*.c" /Fo"%OUT%\lua\\" || exit /b 1
%CXX% /I "%OUT%" "%HERE%test_modchars_lua.cpp" "%OUT%\lua\*.obj" /Fo"%OUT%\\" /Fe"%OUT%\test_modchars_lua.exe" || exit /b 1
"%OUT%\test_modchars_lua.exe" || exit /b 1
echo == charhost's vtable words as source answers (bh_charports.h; no module word written on OpenHoD)
python "%HERE%..\behaviour\check_charports.py" || exit /b 1
%CXX% "%HERE%test_charports.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_charports.exe" || exit /b 1
"%OUT%\test_charports.exe" || exit /b 1
echo == casts of other characters: the router (bh_castroute.h) under Soma's and Shanoa's own recompiled state code
%CXX% "%HERE%test_castroute.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_castroute.exe" || exit /b 1
"%OUT%\test_castroute.exe" || exit /b 1
echo == weapon skills and martial arts of other characters: the port of the command step under the modules' own code
%CXX% /DHOD_PORT_TEST "%HERE%test_charcommands.cpp" "%HERE%..\chars\commands_game.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_charcommands.exe" || exit /b 1
"%OUT%\test_charcommands.exe" || exit /b 1
echo == F5: the engine's item calls on a mod's extension item ids (bh_itemext.h: hod.equip / owned / mastery)
%CXX% "%HERE%test_itemext.cpp" "%HERE%..\items\items.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_itemext.exe" || exit /b 1
"%OUT%\test_itemext.exe" || exit /b 1
echo == script values: the items and characters of an api 2 behaviour mod (bh_values.h)
%CXX% "%HERE%test_values.cpp" "%HERE%..\items\items.cpp" "%HERE%..\ids\uuid.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_values.exe" || exit /b 1
"%OUT%\test_values.exe" || exit /b 1
echo == level scripts: a level's script runs only in its own chapter (bh_levelscript.h against stand-ins for the reload steps)
%CXX% "%HERE%test_levelscript.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_levelscript.exe" || exit /b 1
"%OUT%\test_levelscript.exe" || exit /b 1
echo == F5: base clones' own AI in source (bh_clonesai.h: the proxy's bcx.h, the settings, the hooks' dispatch)
python "%HERE%..\behaviour\gen_clonesai.py" --check || exit /b 1
%CXX% "%HERE%test_f5ai.cpp" "%HERE%..\clones.cpp" "%HERE%..\enemyrec.cpp" "%HERE%..\ids\uuid.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_f5ai.exe" || exit /b 1
"%OUT%\test_f5ai.exe" || exit /b 1
echo == the stage's cells a row at a time, the object table a block at a time: the same answers (T-recomp-fork-cell-reads-by-row)
del "%OUT%\test_cell_rows_cut.inc" 2>nul
for %%F in (behaviour_game_cell behaviour_game_cell_row behaviour_game_actors) do (
  python "%HERE%extract_fn.py" "%HERE%..\behaviour\proxy\hodproxy\features.h" "%OUT%\test_cell_rows_part.inc" %%F || exit /b 1
  type "%OUT%\test_cell_rows_part.inc" >> "%OUT%\test_cell_rows_cut.inc"
)
%CXX% /I "%OUT%" "%HERE%test_cell_rows.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_cell_rows.exe" || exit /b 1
"%OUT%\test_cell_rows.exe" || exit /b 1
echo == F5: the engine's game facts: the fast reads answer as the model does (behaviour/bh_model.cpp)
%CXX% "%HERE%test_bh_model.cpp" "%HERE%..\behaviour\bh_model.cpp" "%HERE%..\api\model\model.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_bh_model.exe" || exit /b 1
"%OUT%\test_bh_model.exe" || exit /b 1
echo == F5: the overlay layer through the SDK's native overlay (bh_overlay_layer.h: list, camera, picture, texts, panel)
%CXX% "%HERE%test_overlay_layer.cpp" "%HERE%..\behaviour\bh_overlay_layer.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_overlay_layer.exe" || exit /b 1
"%OUT%\test_overlay_layer.exe" || exit /b 1
echo == game API model: fields.toml, model_gen.h, the views and the boot check
python "%HERE%..\api\model\gen_model.py" --check || exit /b 1
python "%HERE%test_gen_model.py" || exit /b 1
%CXX% "%HERE%test_api_model.cpp" "%HERE%..\api\model\model.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_api_model.exe" || exit /b 1
"%OUT%\test_api_model.exe" || exit /b 1
echo == spawn: run-time enemy spawns (the queue, refusals, declared kinds, tickets, SPN, the net id)
%CXX% "%HERE%test_spawn.cpp" "%HERE%..\spawn\spawn.cpp" "%HERE%..\ids\uuid.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_spawn.exe" || exit /b 1
"%OUT%\test_spawn.exe" || exit /b 1
echo == let go: an enemy that lets go another one, on up to four PCs (spawn/letgo.h)
%CXX% "%HERE%test_letgo.cpp" "%HERE%..\spawn\letgo.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_letgo.exe" || exit /b 1
"%OUT%\test_letgo.exe" || exit /b 1
echo == stage orders: what a level script changes in its stage (blocks, wire, objects on PCs in different phases)
%CXX% "%HERE%test_stageorder.cpp" "%HERE%..\stageorder\stageorder.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_stageorder.exe" || exit /b 1
"%OUT%\test_stageorder.exe" || exit /b 1
echo == a script's orders on the game's own lamp, shutters and lever
%CXX% "%HERE%test_stageorder_game.cpp" "%HERE%..\stageorder\stageorder.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_stageorder_game.exe" || exit /b 1
"%OUT%\test_stageorder_game.exe" || exit /b 1
echo == a kind the stage has only in a spawner is declared for run-time spawns
python "%HERE%cut_ports.py" "%HERE%..\levelrules\levelrules_ports.cpp" "%OUT%\pool_declared.inc" sub_8224C8B8 || exit /b 1
%CXX% /I "%OUT%" "%HERE%test_pool_declared.cpp" "%HERE%..\spawn\spawn.cpp" "%HERE%..\ids\uuid.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_pool_declared.exe" || exit /b 1
"%OUT%\test_pool_declared.exe" || exit /b 1
echo == grab: held and thrown enemies, the core (rules, table, mover, the hits of a throw)
%CXX% "%HERE%test_grab.cpp" "%HERE%..\grab\grab.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_grab.exe" || exit /b 1
"%OUT%\test_grab.exe" || exit /b 1
echo == grab: the authors' "Can be grabbed" switches (kinds\enemy_grab.txt; per type and per placement, nearer wins)
%CXX% "%HERE%test_grab_switch.cpp" "%HERE%..\grab\grab.cpp" "%HERE%..\grab\grab_switch.cpp" "%HERE%..\ids\uuid.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_grab_switch.exe" || exit /b 1
"%OUT%\test_grab_switch.exe" || exit /b 1
echo == grab: the base think and update with nobody held against the game's generated originals; a held enemy; the
echo    shape registration and the hit
%CXX% /DHOD_PORT_TEST "%HERE%test_grab_ports.cpp" "%HERE%..\grab\grab.cpp" "%HERE%..\grab\grab_ports.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_grab_ports.exe" || exit /b 1
"%OUT%\test_grab_ports.exe" || exit /b 1
echo == grab: the game side on a fake guest memory (the drain, the enemy's step, every end, the test grab)
%CXX% /DHOD_PORT_TEST "%HERE%test_grab_game.cpp" "%HERE%..\grab\grab.cpp" "%HERE%..\grab\grab_game.cpp" "%HERE%..\grab\grab_switch.cpp" ^
  "%HERE%..\spawn\spawn.cpp" "%HERE%..\ids\uuid.cpp" "%HERE%..\api\model\model.cpp" "%HERE%..\bus.cpp" ^
  "%HERE%..\hooks_gen.cpp" "%HERE%..\..\crash_context.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_grab_game.exe" || exit /b 1
"%OUT%\test_grab_game.exe" || exit /b 1
echo == grab: the online side (refusals, stages, whose PC makes the strikes, the locks; the rules between several PCs:
echo    src\online\tests\test_grabsync.cpp)
%CXX% /DHOD_PORT_TEST "%HERE%test_grab_online.cpp" "%HERE%..\grab\grab.cpp" "%HERE%..\..\online\game\grabsync.cpp" ^
  "%HERE%..\..\online\game\grabsync_game.cpp" "%HERE%..\..\online\game\owners.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_grab_online.exe" || exit /b 1
"%OUT%\test_grab_online.exe" || exit /b 1
echo == enemy_info: what an enemy is and its size, from Lua and WebAssembly (base, DLC, custom, bosses, stale handles)
del "%OUT%\test_enemyinfo.inc" 2>nul
set BHENGINE=%HERE%..\behaviour\proxy\hodproxy\behaviour
for %%F in (bh_game_api.h:enemy_guest bh_lua.h:lm_to_handle bh_loader.h:lua_names bh_loader.h:fork_lua_wants) do (
  for /f "tokens=1,2 delims=:" %%A in ("%%F") do (
    python "%HERE%extract_fn.py" "%BHENGINE%\%%A" "%OUT%\test_enemyinfo_part.inc" %%B || exit /b 1
    type "%OUT%\test_enemyinfo_part.inc" >> "%OUT%\test_enemyinfo.inc"
  )
)
%CXX% -Wno-unused-function /DHOD_PORT_TEST /I "%OUT%" "%HERE%test_enemyinfo.cpp" "%HERE%..\grab\grab.cpp" "%HERE%..\grab\grab_game.cpp" "%HERE%..\grab\grab_switch.cpp" ^
  "%HERE%..\spawn\spawn.cpp" "%HERE%..\ids\uuid.cpp" "%HERE%..\api\model\model.cpp" "%HERE%..\bus.cpp" ^
  "%HERE%..\hooks_gen.cpp" "%HERE%..\..\crash_context.cpp" "%OUT%\lua\*.obj" /Fo"%OUT%\\" /Fe"%OUT%\test_enemyinfo.exe" || exit /b 1
"%OUT%\test_enemyinfo.exe" || exit /b 1
echo == grab from a script: the whole behaviour engine, a Lua mod and a WebAssembly module (the four damage moments alone
echo    and together, landings, kills, the ride, the pit, mistakes, the stage's end)
set /p BHW3FLAGS=<"%BHENGINE%\vendor\flags.txt"
if not exist "%OUT%\wasm3" mkdir "%OUT%\wasm3"
%CXX% /std:clatest /D_CRT_SECURE_NO_WARNINGS -w %BHW3FLAGS% /c "%BHENGINE%\wasm3\*.c" /Fo"%OUT%\wasm3\\" || exit /b 1
%CXX% -w %BHW3FLAGS% /DHOD_PORT_TEST /I "%BHENGINE%\wasm3" /I "%BHENGINE%\lua" "%HERE%test_grab_script.cpp" "%HERE%..\items\items.cpp" ^
  "%HERE%..\grab\grab.cpp" "%HERE%..\grab\grab_game.cpp" "%HERE%..\grab\grab_switch.cpp" "%HERE%..\grab\grab_ports.cpp" "%HERE%..\spawn\spawn.cpp" "%HERE%..\ids\uuid.cpp" ^
  "%HERE%..\api\model\model.cpp" "%HERE%..\bus.cpp" "%HERE%..\hooks_gen.cpp" "%HERE%..\..\crash_context.cpp" "%OUT%\lua\*.obj" "%OUT%\wasm3\*.obj" ^
  user32.lib advapi32.lib /Fo"%OUT%\\" /Fe"%OUT%\test_grab_script.exe" || exit /b 1
"%OUT%\test_grab_script.exe" || exit /b 1
echo == script enemies: the brain, from the package's data to a script that walks the body (behaviour/bh_enemybrain.h)
if not exist "%OUT%\wasm3" mkdir "%OUT%\wasm3"
if not exist "%OUT%\wasm3\m3_env.obj" %CXX% /std:clatest /D_CRT_SECURE_NO_WARNINGS -w %BHW3FLAGS% /c "%BHENGINE%\wasm3\*.c" /Fo"%OUT%\wasm3\\" || exit /b 1
%CXX% -w %BHW3FLAGS% /DHOD_PORT_TEST /I "%BHENGINE%\wasm3" /I "%BHENGINE%\lua" "%HERE%test_enemybrain.cpp" "%HERE%..\items\items.cpp" ^
  "%HERE%..\..\online\game\enemyblows.cpp" "%HERE%..\..\online\game\enemywords.cpp" "%HERE%..\..\online\game\modmsg.cpp" "%HERE%..\ids\uuid.cpp" "%HERE%..\ids\json_min.cpp" "%OUT%\lua\*.obj" "%OUT%\wasm3\*.obj" user32.lib advapi32.lib /Fo"%OUT%\\" /Fe"%OUT%\test_enemybrain.exe" || exit /b 1
"%OUT%\test_enemybrain.exe" "%HERE%enemy_snort.lua" || exit /b 1
echo == script enemies: copies of base-game enemies with their AI in Lua (behaviour/bh_clonescript.h)
if not exist "%OUT%\wasm3" mkdir "%OUT%\wasm3"
if not exist "%OUT%\wasm3\m3_env.obj" %CXX% /std:clatest /D_CRT_SECURE_NO_WARNINGS -w %BHW3FLAGS% /c "%BHENGINE%\wasm3\*.c" /Fo"%OUT%\wasm3\\" || exit /b 1
%CXX% -w %BHW3FLAGS% /DHOD_PORT_TEST /I "%BHENGINE%\wasm3" /I "%BHENGINE%\lua" "%HERE%test_clonescript.cpp" "%HERE%..\items\items.cpp" ^
  "%HERE%..\ids\uuid.cpp" "%HERE%..\ids\json_min.cpp" "%OUT%\lua\*.obj" "%OUT%\wasm3\*.obj" user32.lib advapi32.lib /Fo"%OUT%\\" /Fe"%OUT%\test_clonescript.exe" || exit /b 1
"%OUT%\test_clonescript.exe" || exit /b 1
echo == script enemies: they move as today's compiled ones, frame by frame, on the game's own map code; the cost of 200
if not exist "%OUT%\wasm3" mkdir "%OUT%\wasm3"
if not exist "%OUT%\wasm3\m3_env.obj" %CXX% /std:clatest /D_CRT_SECURE_NO_WARNINGS -w %BHW3FLAGS% /c "%BHENGINE%\wasm3\*.c" /Fo"%OUT%\wasm3\\" || exit /b 1
%CXX% -w %BHW3FLAGS% /DHOD_PORT_TEST /I "%BHENGINE%\wasm3" /I "%BHENGINE%\lua" "%HERE%test_enemyhost.cpp" "%HERE%..\items\items.cpp" ^
  "%HERE%..\scriptenemy\body.cpp" "%HERE%..\scriptenemy\shot.cpp" "%HERE%..\scriptenemy\modshots.cpp" "%HERE%..\scriptenemy\kinds.cpp" "%HERE%..\ids\registry.cpp" "%HERE%..\ids\uuid.cpp" "%HERE%..\ids\json_min.cpp" ^
  "%OUT%\lua\*.obj" "%OUT%\wasm3\*.obj" user32.lib advapi32.lib /Fo"%OUT%\\" /Fe"%OUT%\test_enemyhost.exe" || exit /b 1
"%OUT%\test_enemyhost.exe" "%HERE%enemy_host_trace.txt" || exit /b 1
echo == stage start: every script hears stage_start once, with the stage's UUID, when its chapter is known (bh_stagestart.h)
%CXX% -w %BHW3FLAGS% /DHOD_PORT_TEST /I "%BHENGINE%\wasm3" /I "%BHENGINE%\lua" "%HERE%test_stagestart.cpp" "%HERE%..\items\items.cpp" ^
  "%HERE%..\ids\uuid.cpp" "%OUT%\lua\*.obj" "%OUT%\wasm3\*.obj" user32.lib advapi32.lib /Fo"%OUT%\\" /Fe"%OUT%\test_stagestart.exe" || exit /b 1
"%OUT%\test_stagestart.exe" || exit /b 1
echo == attack speed and weapon clips of two players on two workers at once (features.h behaviour_weapon_scope)
python "%HERE%cut_weapon_scope.py" "%HERE%..\behaviour\proxy\hodproxy\features.h" "%OUT%\weapon_scope.inc" || exit /b 1
%CXX% /I "%OUT%" "%HERE%test_weaponscope.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_weaponscope.exe" || exit /b 1
"%OUT%\test_weaponscope.exe" || exit /b 1
echo == game API core: api.toml, the dispatch, the drain point, arming, events, handles, lock order
rem @quiet
python "%HERE%..\api\gen_api.py" --check || exit /b 1
python "%HERE%test_gen_api.py" || exit /b 1
%CXX% "%HERE%test_api_core.cpp" "%HERE%..\api\api.cpp" "%HERE%..\api\api_gen.cpp" "%HERE%..\api\api_reads.cpp" "%HERE%..\api\api_sense.cpp" "%HERE%..\api\api_ext.cpp" ^
  "%HERE%..\api\api_commands.cpp" "%HERE%..\picture.cpp" "%HERE%..\levelevents\clear_request.cpp" "%HERE%..\spawn\spawn.cpp" "%HERE%..\api\api_input.cpp" "%HERE%..\items\items_inv.cpp" "%HERE%..\items\items_mastery.cpp" "%HERE%..\items\items.cpp" "%HERE%..\ids\uuid.cpp" "%HERE%..\ids\json_min.cpp" "%HERE%..\ids\registry.cpp" ^
  "%HERE%..\api\json.cpp" "%HERE%..\api\model\model.cpp" "%HERE%..\bus.cpp" "%HERE%..\hooks_gen.cpp" "%HERE%..\..\crash_context.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_api_core.exe" || exit /b 1
"%OUT%\test_api_core.exe" || exit /b 1
echo == game API pipe: tokens, hello and grants, batch, snapshots and drops, subs, limits, the online gate
rem @alone
%CXX% "%HERE%test_api_pipe.cpp" "%HERE%..\api\api_pipe.cpp" "%HERE%..\platform\localstream.cpp" "%HERE%..\api\api.cpp" "%HERE%..\api\api_gen.cpp" ^
  "%HERE%..\api\api_reads.cpp" "%HERE%..\api\api_sense.cpp" "%HERE%..\api\api_ext.cpp" "%HERE%..\api\json.cpp" "%HERE%..\api\model\model.cpp" "%HERE%..\bus.cpp" ^
  "%HERE%..\api\api_commands.cpp" "%HERE%..\picture.cpp" "%HERE%..\levelevents\clear_request.cpp" "%HERE%..\spawn\spawn.cpp" "%HERE%..\api\api_input.cpp" "%HERE%..\items\items_inv.cpp" "%HERE%..\items\items_mastery.cpp" "%HERE%..\items\items.cpp" "%HERE%..\ids\uuid.cpp" "%HERE%..\ids\json_min.cpp" "%HERE%..\ids\registry.cpp" ^
  "%HERE%..\hooks_gen.cpp" "%HERE%..\..\crash_context.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_api_pipe.exe" || exit /b 1
"%OUT%\test_api_pipe.exe" || exit /b 1
echo == game API commands: game calls on a fake guest, grants, the online gate, drain order, writable limits, input
%CXX% "%HERE%test_api_commands.cpp" "%HERE%..\api\api.cpp" "%HERE%..\api\api_gen.cpp" "%HERE%..\api\api_reads.cpp" "%HERE%..\api\api_sense.cpp" "%HERE%..\api\api_ext.cpp" ^
  "%HERE%..\api\api_commands.cpp" "%HERE%..\picture.cpp" "%HERE%..\levelevents\clear_request.cpp" "%HERE%..\spawn\spawn.cpp" "%HERE%..\api\api_input.cpp" "%HERE%..\items\items_inv.cpp" "%HERE%..\items\items_mastery.cpp" "%HERE%..\api\json.cpp" "%HERE%..\items\items.cpp" "%HERE%..\ids\uuid.cpp" "%HERE%..\ids\json_min.cpp" "%HERE%..\ids\registry.cpp" ^
  "%HERE%..\api\model\model.cpp" "%HERE%..\bus.cpp" "%HERE%..\hooks_gen.cpp" "%HERE%..\..\crash_context.cpp" ^
  "%HERE%..\chars\looks.cpp" "%HERE%..\chars\looks_picker.cpp" "%HERE%..\chars\looks_api.cpp" ^
  "%HERE%..\chars\palette_hold.cpp" "%HERE%..\chars\palette_set.cpp" "%HERE%..\chars\palette.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_api_commands.exe" || exit /b 1
"%OUT%\test_api_commands.exe" || exit /b 1
echo == game API 6 source: the identity registry and the Compendium table behind ids.* / save.bestiary
%CXX% /DHOD_PORT_TEST "%HERE%test_api_ids_source.cpp" "%HERE%..\api\api_ids_source.cpp" "%HERE%..\bestiary.cpp" "%HERE%..\chars\notinstalled.cpp" ^
  "%HERE%..\chars\chars.cpp" "%HERE%..\ids\uuid.cpp" "%HERE%..\ids\json_min.cpp" "%HERE%..\ids\registry.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_api_ids_source.exe" || exit /b 1
"%OUT%\test_api_ids_source.exe" || exit /b 1
echo == controls: the fork's controller bindings, the OHCB chunk through the save's extension area
%CXX% /DHOD_PORT_TEST "%HERE%test_controls.cpp" "%HERE%..\controls.cpp" "%HERE%..\ports\controls_save.cpp" ^
  "%HERE%..\ports\savefile.cpp" "%HERE%..\texts.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_controls.exe" || exit /b 1
"%OUT%\test_controls.exe" || exit /b 1
echo == direct play: the request, resolving, the boot and menu entries on a fake guest memory
%CXX% /DHOD_PORT_TEST "%HERE%test_play.cpp" "%HERE%..\play\play.cpp" "%HERE%..\play\play_game.cpp" "%HERE%..\nextchapter\nextchapter.cpp" ^
  "%HERE%..\chars\chars.cpp" "%HERE%..\ids\uuid.cpp" "%HERE%..\ids\json_min.cpp" "%HERE%..\ids\registry.cpp" ^
  /Fo"%OUT%\\" /Fe"%OUT%\test_play.exe" || exit /b 1
"%OUT%\test_play.exe" || exit /b 1
echo == test keys (HOD_TEST_KEYS=1): the held state scripts read
%CXX% "%HERE%test_test_keys.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_test_keys.exe" || exit /b 1
"%OUT%\test_test_keys.exe" || exit /b 1
echo == direct play: the scratch save (paths, seeding a copy under TEMP, the API save argument)
%CXX% "%HERE%test_play_scratch.cpp" "%HERE%..\play\scratch.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_play_scratch.exe" || exit /b 1
"%OUT%\test_play_scratch.exe" || exit /b 1
echo == shader pre-compile: the shader.arc reader and the seed's shader list (made-up files; HOD_SHADER_ARC=path also reads a real archive)
%CXX% "%HERE%test_shader_arc.cpp" "%HERE%..\shader_arc.cpp" "%HERE%..\shader_list.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_shader_arc.exe" || exit /b 1
if defined HOD_SHADER_ARC ("%OUT%\test_shader_arc.exe" "%HOD_SHADER_ARC%" || exit /b 1) else ("%OUT%\test_shader_arc.exe" || exit /b 1)
echo == started without HoD Tools: openhod.json's tools_dir, the launcher F6 opens
%CXX% "%HERE%test_launcher.cpp" "%HERE%..\launcher.cpp" "%HERE%..\api\json.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_launcher.exe" || exit /b 1
"%OUT%\test_launcher.exe" || exit /b 1
echo == started without HoD Tools: the record of the last start, on made-up folders
%CXX% "%HERE%test_laststart.cpp" "%HERE%..\laststart.cpp" "%HERE%..\api\json.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_laststart.exe" || exit /b 1
"%OUT%\test_laststart.exe" || exit /b 1
echo == no cap on the title's memory, on the SDK's setting
%CXX% "%HERE%test_memory_cap.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_memory_cap.exe" /link "%SDK%\lib\rexkernel.lib" "%SDK%\lib\rexbase.lib" || exit /b 1
"%OUT%\test_memory_cap.exe" || exit /b 1
echo == memory for a mod's draws: they end before the game's memory does (behaviour/bh_drawroom.h)
%CXX% "%HERE%test_drawroom.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_drawroom.exe" || exit /b 1
"%OUT%\test_drawroom.exe" || exit /b 1
echo == the sound feed: its log lines (src/hod/sound/feed.h)
%CXX% "%HERE%test_soundfeed.cpp" /Fo"%OUT%\\" /Fe"%OUT%\test_soundfeed.exe" || exit /b 1
"%OUT%\test_soundfeed.exe" || exit /b 1
echo == ports: the ports of 14 source files (portfuzz\port_fuzz.py PORT_FILES) against the generated originals on made-up inputs (portfuzz: needs a current generated tree)
if defined GENTREE (
  python "%HERE%portfuzz\port_fuzz.py" "%REPO%." "%OUT%\portfuzz" --sdk "%SDK%" --runs 30000 --ms 1000 || exit /b 1
) else echo SKIPPED: the port fuzzer did not run: no current generated tree (scripts\build.py --codegen-only makes one)
exit /b 0
