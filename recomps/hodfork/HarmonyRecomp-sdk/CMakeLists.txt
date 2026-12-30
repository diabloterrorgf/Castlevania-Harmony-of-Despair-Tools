# harmonyrecomp - ReXGlue Recompiled Project
#
# The SDK package provides rexglue_project and the rexglue_setup_* functions (ReXGlue v0.14).
# scripts/build.py writes harmonyrecomp_manifest.toml (from harmonyrecomp_manifest.base.toml, the
# title update and your DLC) and runs codegen; the build's own codegen step then finds nothing to do.

cmake_minimum_required(VERSION 3.25)
project(harmonyrecomp LANGUAGES CXX)
# Nothing that is built names the folders it was built in (the SDK's folder is added below, once it is known).
include("${CMAKE_CURRENT_SOURCE_DIR}/cmake/map_source_paths.cmake")
map_source_paths("${CMAKE_CURRENT_SOURCE_DIR}" "${CMAKE_CURRENT_BINARY_DIR}" "${CMAKE_ANDROID_NDK}" "${ANDROID_NDK}")

set(CMAKE_CXX_STANDARD 23)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

# What differs per platform (system libraries, GameNetworkingSockets, WAMR's files) comes from here.
include("${CMAKE_CURRENT_SOURCE_DIR}/cmake/hod_targets.cmake")
hod_detect_target(_hod_detected)
set(HOD_TARGET "${_hod_detected}" CACHE STRING "Build target, found from the system (set by hand only in tests)")
hod_load_target("${HOD_TARGET}")
message(STATUS "OpenHoD target: ${HOD_TARGET}")
if (NOT HOD_OS STREQUAL "windows")
  add_compile_options(-fsigned-char)   # plain char is unsigned on arm64 Linux and Android; the code expects x64's
endif ()

if (REXSDK_DIR)
  add_subdirectory("${REXSDK_DIR}" rexglue-sdk)
else ()
  find_package(rexglue 0.14.0 REQUIRED CONFIG)
  cmake_path(SET _hod_sdk NORMALIZE "${rexglue_DIR}/../../..")   # (lib/cmake/rexglue)
  map_source_paths("${_hod_sdk}")
endif ()
# GameNetworkingSockets' folder, by default recomps/hodfork/gns-out/<platform>. Its paths are mapped here, because a
# target only gets the options that were there when it was added.
set(HARMONYRECOMP_GNS_DIR "${CMAKE_CURRENT_SOURCE_DIR}/../gns-out/${HOD_GNS_PLATFORM}" CACHE PATH "GameNetworkingSockets install")
map_source_paths("${HARMONYRECOMP_GNS_DIR}")
# A build for another platform (scripts/build.py --target): the build's own codegen step must run this PC's rexglue,
# not the one the target's SDK was built with.
set(HOD_HOST_REXGLUE "" CACHE FILEPATH "rexglue tool of this PC's SDK, when building for another platform")
if (HOD_HOST_REXGLUE)
  if (NOT TARGET rex::rexglue)
    add_executable(rex::rexglue IMPORTED)
  endif ()
  foreach (_hod_c IN ITEMS "" _DEBUG _RELEASE _RELWITHDEBINFO _MINSIZEREL)
    set_target_properties(rex::rexglue PROPERTIES IMPORTED_LOCATION${_hod_c} "${HOD_HOST_REXGLUE}")
  endforeach ()
endif ()
if (NOT EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/harmonyrecomp_manifest.toml")
  message(FATAL_ERROR "harmonyrecomp_manifest.toml is missing: build with scripts/build.py, which "
                      "writes it from harmonyrecomp_manifest.base.toml")
endif ()
# Each module's indirect-call table address is the manifest key function_table_base, which
# scripts/build.py sets (the main module at 0x8C000000, the DLLs packed from 0x8D000000).
rexglue_project(harmonyrecomp OUTPUT_DIR generated/default)

# Host sources. src/main.cpp stays on the executable.
# Not built yet on the v0.14 branch (docs/research/FORK_SDK_NEWEST.md section 7):
#   P4 (UI) done: ui_overlays (F6/F2/F7/F11, notices) and crash_log. The old graphics_menu, controls_menu,
#   settings_tabs, notice and update_check are gone: those settings and the update check moved to the HoD Tools
#   Mod Loader (OPENHOD_LAUNCHER_SPEC.md in the HoD Tools repo).
#   Online: v0.8's netplay/* and online_menu are replaced by src/online (F7, F7_ONLINE.md in the HoD Tools repo).
set(HARMONYRECOMP_HOST_SOURCES
    src/config_migration.cpp
    src/settings.cpp
    src/widescreen.cpp
    src/game_fixes.cpp
    src/names.cpp
    src/save_place.cpp
    src/saves.cpp
    src/dlc.cpp
    src/crash_context.cpp
    src/crash_log.cpp
    src/crash_log_linux.cpp
    src/crash_map.cpp
    src/ui_overlays.cpp
    src/icon/window_icon.cpp
    src/pad_remap.cpp
    src/controller_remap.cpp
    # OpenHoD mod host (src/hod/host.h)
    src/hod/api/api.cpp
    src/hod/api/api_commands.cpp
    src/hod/api/api_game.cpp
    src/hod/api/api_gen.cpp
    src/hod/api/api_input.cpp
    src/hod/api/api_pipe.cpp
    src/hod/api/api_reads.cpp
    src/hod/api/api_sense.cpp
    src/hod/api/api_ext.cpp
    src/hod/api/api_ids_source.cpp
    src/hod/api/json.cpp
    src/hod/api/model/model.cpp
    src/hod/api/model/model_game.cpp
    src/hod/platform/localstream.cpp
    src/hod/softpad/feed.cpp
    src/hod/softpad/driver.cpp
    # a phone's touch controls as a pad (touchpad.h)
    src/hod/touchpad/touchpad.cpp
    src/hod/touchpad/item_game.cpp
    # a phone's picture while the game starts (startpicture.h)
    src/hod/startpicture/startpicture_game.cpp
    src/hod/behaviour/bh_host.cpp
    src/hod/behaviour/bh_model.cpp
    src/hod/behaviour/bh_overlay_layer.cpp
    src/hod/bosscopy.cpp
    src/hod/bosscopy_game.cpp
    src/hod/bestiary.cpp
    src/hod/bestiary_seen.cpp
    src/hod/bus.cpp
    src/hod/clones.cpp
    src/hod/dlcvar.cpp
    src/hod/wallturn.cpp
    src/hod/enemyruns.cpp
    src/hod/clones_game.cpp
    src/hod/collision.cpp
    src/hod/collision_gen.cpp
    src/hod/enemyrec.cpp
    src/hod/files.cpp
    src/hod/files_vfs.cpp
    src/hod/guestfn.cpp
    src/hod/hooks_gen.cpp
    src/hod/host.cpp
    src/hod/ids/ids_game.cpp
    src/hod/ids/json_min.cpp
    src/hod/ids/registry.cpp
    src/hod/ids/uuid.cpp
    # the character table as a working set (OPENHOD_UUID_CONTENT.md §4a: run ids by UUID, Load/Unload)
    src/hod/chars/chars.cpp
    src/hod/chars/chars_game.cpp
    # every character of a content package (charpack.h; ports/char_table.inc: the table builder's copy-port)
    src/hod/chars/charpack.cpp
    src/hod/ports/char_table.cpp
    src/hod/chars/table_build.cpp
    src/hod/chars/modules.cpp
    src/hod/chars/modules_game.cpp
    src/hod/chars/modules_ports_game.cpp
    src/hod/chars/commands_game.cpp
    src/hod/chars/equip.cpp
    src/hod/chars/rows.cpp
    src/hod/chars/rows_save.cpp
    src/hod/chars/select.cpp
    src/hod/chars/select_game.cpp
    src/hod/chars/selvoice.cpp
    src/hod/chars/selvoice_game.cpp
    src/hod/chars/sets.cpp
    src/hod/chars/sets_game.cpp
    src/hod/chars/sets_save.cpp
    src/hod/chars/groups.cpp
    src/hod/chars/groups_game.cpp
    src/hod/chars/groups_save.cpp
    # looks: the entries mods add to a character's color picker (looks.h; HoD Tools OPENHOD_LOOKS.md)
    src/hod/chars/looks.cpp
    src/hod/chars/looks_api.cpp
    src/hod/chars/looks_game.cpp
    src/hod/chars/looks_net.cpp
    src/hod/chars/notinstalled.cpp
    src/hod/chars/notinstalled_pair.cpp
    src/hod/chars/looks_picker.cpp
    src/hod/chars/looks_save.cpp
    # custom palettes (palette.h; HoD Tools OPENHOD_CUSTOM_PALETTES.md)
    src/hod/chars/palette.cpp
    src/hod/chars/palette_edit.cpp
    src/hod/chars/palette_page.cpp
    src/hod/chars/palette_files.cpp
    src/hod/chars/palette_rows.cpp
    src/hod/chars/palette_set.cpp
    src/hod/chars/palette_game.cpp
    src/hod/chars/palette_hold.cpp
    src/hod/chars/palette_save.cpp
    src/hod/chars/palette_name.cpp
    src/hod/chars/palette_pixels.cpp
    src/hod/chars/looks_stage.cpp
    src/hod/ports/palette_late_game.cpp
    # a non-official character's weapon art by its "weapon_sprites" declaration (wsprites.h; ports/weapon_art.inc:
    # the weapon object's art loader's copy-port)
    src/hod/chars/wsprites.cpp
    src/hod/ports/weapon_art.cpp
    src/hod/inputs.cpp
    src/hod/laststart.cpp
    src/hod/laststart_game.cpp
    src/hod/launcher.cpp
    src/hod/launcher_game.cpp
    src/hod/modules.cpp
    src/hod/options.cpp
    src/hod/play/play.cpp
    src/hod/play/play_game.cpp
    src/hod/play/scratch.cpp
    src/hod/shader_arc.cpp
    src/hod/shader_arc_game.cpp
    src/hod/picture.cpp
    src/hod/shader_list.cpp
    src/hod/slots.cpp
    src/hod/moduleof.cpp
    src/hod/moduleof_game.cpp
    # an enemy whose module can't load is left out of the stage (standin.h)
    src/hod/standin_game.cpp
    src/hod/test_keys.cpp
    # the game's own code changed in source (REX_HOOK_RAW ports, FORK_HEAP_AND_CHAPTERS_DESIGN.md)
    src/hod/ports/soundheap.cpp
    src/hod/ports/soundcues.cpp
    src/hod/ports/voices.cpp
    src/hod/ports/soundlists.cpp
    src/hod/ports/objheap.cpp
    src/hod/ports/guestroom.cpp
    src/hod/ports/guestroom_game.cpp
    # what a stage holds and what is free: the game API's stage.capacity (capacity.h)
    src/hod/capacity_game.cpp
    # frame pacing: functions that stepped per call, scaled by the frame time (framestep.h)
    src/hod/ports/fs_brauner.cpp
    src/hod/ports/fs_deadwarrior.cpp
    src/hod/ports/fs_aliothink.cpp
    src/hod/ports/fs_aliorumnas.cpp
    src/hod/ports/fs_amalaric.cpp
    src/hod/ports/fs_cavetroll.cpp
    src/hod/ports/fs_peepingeye.cpp
    src/hod/ports/fs_deathobj.cpp
    src/hod/ports/fs_frozenshade.cpp
    src/hod/ports/fs_dracula.cpp
    src/hod/ports/fs_ectoplasm.cpp
    src/hod/ports/fs_moldycorpse.cpp
    src/hod/ports/fs_menace.cpp
    src/hod/ports/fs_brauner_shots.cpp
    src/hod/ports/fs_harpy.cpp
    src/hod/ports/fs_homing.cpp
    src/hod/ports/fs_d_shotramp.cpp
    src/hod/ports/fs_d_shotfriction.cpp
    src/hod/ports/fs_d_trollhit.cpp
    src/hod/ports/fs_d_dwpart.cpp
    src/hod/ports/fs_d_feather.cpp
    src/hod/ports/fs_d_ubfade.cpp
    src/hod/ports/fs_d_sptrail.cpp
    src/hod/ports/fs_d_spcentre.cpp
    src/hod/ports/fs_mgappear.cpp
    src/hod/ports/fs_splash.cpp
    src/hod/ports/fs_ram02.cpp
    # damage and heal numbers over 9999, whole (ports/bignumbers.cpp)
    src/hod/ports/bignumbers.cpp
    src/hod/ports/fs_misttrail.cpp
    src/hod/ports/fs_sekika.cpp
    src/hod/ports/fs_minoshot.cpp
    src/hod/ports/fs_moldypart.cpp
    src/hod/ports/fs_objgravity.cpp
    src/hod/ports/fs_boneshot.cpp
    src/hod/ports/fs_axeshot.cpp
    src/hod/ports/fs_d_icebreath.cpp
    src/hod/ports/fs_d_breathemit.cpp
    src/hod/ports/fs_e_magic.cpp
    src/hod/ports/fs_e_effects.cpp
    src/hod/ports/fs_e_parts.cpp
    src/hod/ports/fs_f_mg14bottle.cpp
    src/hod/ports/fs_f_sniperarrow.cpp
    src/hod/ports/fs_f_harpyshot.cpp
    src/hod/ports/fs_f_objmove.cpp
    src/hod/ports/fs_f_dllframes.cpp
    src/hod/ports/fs_f_skill41.cpp
    src/hod/ports/fs_f_bodyparts.cpp
    src/hod/ports/fs_f_menaceroll.cpp
    src/hod/ports/fs_f_ram0b.cpp
    src/hod/ports/fs_f_alioshot.cpp
    src/hod/ports/fs_f_sparks.cpp
    src/hod/ports/fs_f_yorickskull.cpp
    src/hod/ports/fs_f_minopart.cpp
    src/hod/ports/fs_f_succ.cpp
    src/hod/ports/fs_f_grasha.cpp
    src/hod/ports/fs_f_ent.cpp
    src/hod/ports/fs_f_amalafire.cpp
    src/hod/ports/fs_f_buer.cpp
    src/hod/ports/fs_f_gyuka.cpp
    src/hod/ports/fs_f_braunermove.cpp
    src/hod/ports/fs_f_braunerbeast.cpp
    src/hod/ports/fs_f_dokurolls.cpp
    src/hod/ports/fs_f_drabob.cpp
    src/hod/ports/fs_f_scythe.cpp
    src/hod/ports/fs_f_deathpart.cpp
    src/hod/ports/fs_f_holylightning.cpp
    src/hod/ports/fs_g_gergoth.cpp
    src/hod/ports/fs_g_effects.cpp
    src/hod/ports/fs_g_skills.cpp
    src/hod/ports/fs_g_menus.cpp
    # moveslots: the item-id codec and the central decoders' ports (OPENHOD_MOVE_SLOTS.md §3.1)
    src/hod/items/items.cpp
    src/hod/items/items_decl.cpp
    src/hod/items/itemtable.cpp
    src/hod/items/weapon_files.cpp
    # item icons of format 2 mods: the packages' pages behind the game's sheets (icons.h)
    src/hod/items/icons.cpp
    src/hod/items/icons_game.cpp
    src/hod/items/loot.cpp
    src/hod/items/loot_game.cpp
    src/hod/items/items_shots.cpp
    src/hod/items/castas.cpp
    src/hod/items/packrows.cpp
    src/hod/items/packrows_game.cpp
    src/hod/items/shotcopies.cpp
    src/hod/items/shots_game.cpp
    src/hod/items/martial.cpp
    src/hod/items/martial_game.cpp
    src/hod/items/glyphw.cpp
    src/hod/items/glyphw_game.cpp
    src/hod/items/wcat.cpp
    src/hod/items/wcat_game.cpp
    src/hod/items/items_inv.cpp
    src/hod/items/items_mastery.cpp
    src/hod/items/items_replay.cpp
    # replays by UUID: the OHRP chunk in the replay header (replay_ids.h)
    src/hod/play/replay_ids.cpp
    src/hod/play/replay_ids_game.cpp
    # a replay's packing and unpacking threads begin once their maker is through (replay_job.h)
    src/hod/play/replay_job.cpp
    # each replay frame's enemy step, original or scaled (replay_step.h)
    src/hod/play/replay_step.cpp
    src/hod/items/items_save.cpp
    src/hod/items/items_ports.cpp
    src/hod/items/items_walks.cpp
    # chapters 33-99 and the save's extension area (chapters_gen.cpp: copy-ports written by make_ports.py)
    src/hod/ports/chapters.cpp
    src/hod/ports/chapters_gen.cpp
    # the Mod Loader's music choices for chapters above 32 (chapter_music.h)
    src/hod/ports/chapter_music.cpp
    # online chapters 33-99: the unlock tail, the members' masks and the lobby's pairs above 32 (chapter_unlocks.h)
    src/hod/ports/chapter_unlocks.cpp
    # the file table made bigger at boot (filetable.h; its take-a-record copies are in chapters_gen.cpp)
    src/hod/ports/filetable.cpp
    # the entity handle table grows in place past 4096 rows (entitytable.h)
    src/hod/ports/entitytable.cpp
    # the per-frame render command lists sized for the grown entity table, and their capacity check (renderlists.h)
    src/hod/ports/renderlists.cpp
    # as many textures as their handles can number, one that can't be had is left out (texpool.h; the count is set in renderlists.cpp)
    src/hod/ports/texpool.cpp
    # a frame with more drawing than those lists hold goes on in further lists (listchain.h)
    src/hod/ports/listchain.cpp
    # the game's waits for the graphics chip and for a worker's job sleep (quietwait.h)
    src/hod/ports/quietwait.cpp
    # the end of the frame's scratch memory is checked (scratch.h)
    src/hod/ports/scratch.cpp
    # the scene layers hold as many pictures as memory allows, not 4096 (drawlayers.h)
    src/hod/ports/drawlayers.cpp
    # a letter the font lacks comes from the game's Japanese font, in every language (mixedtext.h)
    src/hod/ports/mixedtext.cpp
    # a player's name no font can draw (drawnname.h)
    src/hod/ports/drawnname_game.cpp
    # pictures far outside the screen are not built and not recorded (offscreen.h)
    src/hod/ports/offscreen.cpp
    # the sprite shaders' smoothing weights read like their texels (spriteweight.h)
    src/hod/ports/spriteweight.cpp
    src/hod/ports/spriteweight_game.cpp
    # the player stands still on the screen while the camera holds it in a long fall (heldview.h)
    src/hod/ports/heldview.cpp
    # the collision world's inner tests: points against solids, the touch query without the heap (solids.h)
    src/hod/ports/solids.cpp
    # an effect's update and draw: one look-up under one lock (effects.cpp)
    src/hod/ports/effects.cpp
    # Select a Chapter with a slot per stage (stagelist.h; its copy-ports are in chapters_gen.cpp and page_factory.inc)
    src/hod/ports/stagelist.cpp
    src/hod/ports/savefile.cpp
    src/hod/ports/savefile_game.cpp
    # the save's meta chunk OHMT: the stock block's numbering (save_meta.h)
    src/hod/ports/save_meta.cpp
    # an old save read by the numbers kept beside it (save_record.h)
    src/hod/ports/save_record.cpp
    src/hod/ports/bestiary_ports.cpp
    src/hod/ports/partframe.cpp
    src/hod/ports/bestiary_save.cpp
    src/hod/ports/char_record.cpp
    # the menu book's player cards for a character at any table position (book_cards.h)
    src/hod/ports/book_cards.cpp
    # a player's body in a stage, its own or its look's (chars/looks_stage.h)
    src/hod/ports/player_body.cpp
    src/hod/ports/char_select.cpp
    # its color picker with looks (chars/looks_picker.h), and the picker's texts (sub_824110F8)
    src/hod/ports/looks_picker_game.cpp
    # the custom palette page (chars/palette_page.h; OPENHOD_CUSTOM_PALETTES.md section 3)
    src/hod/ports/palette_page_game.cpp
    src/hod/ports/looks_label.cpp
    # a guest's lobby on a level this PC hasn't got (room_level.h)
    src/hod/ports/room_level.cpp
    # the current character's id and position wide (chars/current.h): the copy-ports of their readers and writers
    # (chars_wide_gen.cpp, written by gen_copyport.py from chars/wide_sites.py)
    src/hod/ports/chars_wide_gen.cpp
    src/hod/ports/compendium_page.cpp
    # the drops format 2 mods give an enemy, on its Compendium page (compendium_drops.h)
    src/hod/ports/compendium_drops.cpp
    # enemy records past a package's 10 places (enemyrec.h): the record loader's copy-port
    src/hod/ports/enemyrec_loader.cpp
    # packages with any number: names, text banks, one chapter for a number (packages.h)
    src/hod/ports/packages.cpp
    src/hod/ports/standin_first.cpp
    # script enemies: an enemy that is only data, its object OpenHoD's own (scriptenemy/brain.h, body.h)
    src/hod/ports/standin_make.cpp
    src/hod/scriptenemy/body.cpp
    src/hod/scriptenemy/dlccopy.cpp
    src/hod/scriptenemy/kinds.cpp
    src/hod/scriptenemy/modshots.cpp
    src/hod/scriptenemy/shot.cpp
    # the in-game Graphics page (OPENHOD_GRAPHICS_MENU.md §6): page-type registry, Settings' sixth row, page 64
    src/hod/ports/settings_pages.cpp
    src/hod/ports/graphics_page_game.cpp
    src/hod/ports/online_page_game.cpp
    # the lobby's invite entries copy the room's number or the direct code (invite.h)
    src/hod/ports/invite_game.cpp
    # no "Xbox LIVE Party" rows on the Multiplayer page and in the lobby's invite list
    src/hod/ports/no_live_party.cpp
    # no box about Xbox LIVE's leaderboards after a stage
    src/hod/ports/no_live_board.cpp
    # no "Gamer Card" in an online room
    src/hod/ports/no_live_card.cpp
    # Quick Match and Create a Team as Join Lobby and Host Lobby, and no Custom Match (match_page.h)
    src/hod/ports/match_page.cpp
    # Host Lobby's form without Private Slots and Country (host_form.h)
    src/hod/ports/host_form.cpp
    # the chapter's title on that form (form_title.h)
    src/hod/ports/form_title.cpp
    src/hod/ports/row_page.cpp
    # Sound Settings' row "Output device" (ports/sound_page.h; the page's update is in chapters_gen.cpp)
    src/hod/ports/sound_page_game.cpp
    src/sound_page.cpp
    # a chapter's own stage time limit (stagetime.h; stage_start.inc: the stage manager's copy-port)
    src/hod/stagetime.cpp
    src/hod/ports/stage_start.cpp
    # the loading page stays up while the stage loads (loading_page.h; the stage task's port in chapters_gen.cpp)
    src/hod/ports/loading_page.cpp
    # the Survival arena (survivalarena.h; the stage start's port in chapters_gen.cpp asks it)
    src/hod/survivalarena.cpp
    # mod text by name and the ids with no string (textkeys.h; T-recomp-fork-text-keys): the text lookup's port
    src/hod/textkeys.cpp
    # every text the host side shows the player, in the six languages (texts.h; the table is texts.inc)
    src/hod/texts.cpp
    src/hod/textkeys_game.cpp
    # ... and banks for package numbers above 63 (ports/textbank.h)
    src/hod/ports/textbank_ports.cpp
    # stage layers drawn from their tiles (tilemap.h; T-recomp-fork-layer-tilemap)
    src/hod/tilemap.cpp
    src/hod/tilemap_game.cpp
    src/hod/ports/tilemap_ports.cpp
    # other picture shapes without stretching (src/widescreen.h; ports/ws_*.inc: back buffer, UI layers, HUD, effects)
    src/hod/ports/widescreen_ports.cpp
    # a level's rules in the game's own code (levelrules.h: warp mirrors, boss rules, patrol paths; ports/lr_*.inc)
    src/hod/levelrules/levelrules.cpp
    src/hod/levelrules/admit.cpp
    # the enemies a stage needs to end: counted before any is made (needed.h)
    src/hod/levelrules/needed.cpp
    # when a stage is known to be a mod chapter's (stagekind.h; called from chapters_gen.cpp's stage start)
    src/hod/levelrules/stagekind.cpp
    src/hod/levelrules/levelrules_ports.cpp
    # placements anywhere in a big level (wideplace.h; ports/wp_*.inc)
    src/hod/wideplace/wideplace_ports.cpp
    src/hod/levelrules/paths.cpp
    # level events (room_changed, boss_defeated, stage_cleared, gimmick) for the game API and hod.on (levelevents.h)
    src/hod/levelevents/levelevents.cpp
    src/hod/levelevents/clear_request.cpp
    # enemies spawned at run time (hod.spawn_enemy, entity.spawn; spawn.h)
    src/hod/spawn/letgo.cpp
    src/hod/spawn/spawn.cpp
    src/hod/spawn/spawn_game.cpp
    # the hint "Pick up" beside a level's own thing (things/things.h)
    src/hod/things/things_game.cpp
    # what a level script changes in its stage: doors, levers, lifts, blocks (stageorder.h)
    src/hod/stageorder/stageorder.cpp
    src/hod/stageorder/stageorder_game.cpp
    # the START menu's rows and Quit Stage (ports/sysmenu.h, quitstage.h; T-recomp-fork-quit-stage)
    src/hod/ports/sysmenu.cpp
    # the main menu without Download Content (mainmenu.h; T-recomp-fork-hide-download-content)
    src/hod/ports/mainmenu.cpp
    src/hod/quitstage/quitstage.cpp
    src/hod/quitstage/quitstage_game.cpp
    # the stage goes on when every player is a skeleton (kinds\skeletons.txt, hod.skeletons_go_on; skeletons.h)
    src/hod/skeletons/skeletons.cpp
    src/hod/skeletons/skeletons_ports.cpp
    # a chapter that leads into another (kinds\next_chapter.txt, hod.next_chapter; nextchapter.h)
    src/hod/nextchapter/nextchapter.cpp
    src/hod/nextchapter/nextchapter_game.cpp
    # the player looks at another app on a phone: the game stands still, online it goes on (away.h)
    src/hod/away/away_game.cpp
    # enemies held and thrown by a player (grab.h; T-recomp-fork-enemy-grab)
    src/hod/grab/grab.cpp
    src/hod/grab/grab_game.cpp
    src/hod/grab/grab_switch.cpp
    src/hod/grab/grab_ports.cpp
    # boss rooms (kinds\boss_rooms.txt: doors sealed for a room's fight, its end; bossroom.h; ports/br_gimmick_make.inc)
    src/hod/bossroom/bossroom.cpp
    src/hod/bossroom/bossroom_game.cpp
    # a level's music zones (kinds\music_zones.txt; musiczones.h; ports/mz_*.inc: the music switch and updater)
    src/hod/musiczones.cpp
    # the sound feed: its two threads at raised priority, empty sound queues in the log (sound/feed.h)
    src/hod/sound/feed_game.cpp
    src/hod/ports/musiczones_ports.cpp
    # the Controller Settings page's tenth row, "Next skill set" (controls.h: the fork's bindings, OHCB in the save)
    src/hod/controls.cpp
    src/hod/ports/controls_page.cpp
    src/hod/ports/controls_save.cpp
    src/graphics_page.cpp
    src/online_page.cpp
    # wide positions on the wire (OPENHOD_NETPOS_DESIGN.md: NetPos codec, ports of the senders and receivers)
    src/hod/net/history.cpp
    src/hod/net/ports_loadout.cpp
    src/hod/net/ports_player.cpp
    src/hod/net/ports_records.cpp
    src/hod/net/ports_type10.cpp
    src/hod/net/ports_types11_16.cpp
    # F7 online (src/online): the link (GNS, direct IP), the mesh and the game binding (sockets, XAM/XNet hooks,
    # sessions, lobby)
    src/online/link/link_gns.cpp
    src/online/link/link_dual.cpp
    # rooms by code, over Cloudflare's relay (T-recomp-fork-relay; HoD Tools OPENHOD_ROOM_CODE_INTERFACE.md)
    src/online/room/client.cpp
    src/online/room/door.cpp
    src/online/room/message.cpp
    src/online/room/seal_monocypher.cpp
    src/online/room/ws_winhttp.cpp
    src/online/room/ws_other.cpp
    src/online/link/steam/link_steam.cpp
    src/online/mesh/mesh.cpp
    src/online/game/vnet.cpp
    src/online/game/faults.cpp
    src/online/game/side.cpp
    src/online/game/nettap.cpp
    src/online/game/chsync.cpp
    src/online/game/chsync_game.cpp
    src/online/game/unlocks.cpp
    src/online/game/looksync.cpp
    src/online/game/palsync.cpp
    src/online/game/palsync_game.cpp
    src/online/game/idsync.cpp
    src/online/game/idsync_game.cpp
    src/online/game/modsync.cpp
    src/online/game/modsync_game.cpp
    src/online/game/modmsg.cpp
    src/online/game/modmsg_game.cpp
    src/online/game/enemyblows.cpp
    src/online/game/enemywords.cpp
    src/online/game/enemywords_game.cpp
    src/online/game/members_map.cpp
    src/online/game/members_guest.cpp
    src/online/game/room.cpp
    src/online/game/netframe.cpp
    src/online/game/netframe_game.cpp
    src/online/game/netlib_game.cpp
    src/online/game/desync.cpp
    src/online/game/desync_game.cpp
    src/online/game/guard.cpp
    src/online/game/owners.cpp
    src/online/game/countsync.cpp
    src/online/game/countsync_game.cpp
    src/online/game/chain.cpp
    src/online/game/chain_game.cpp
    src/online/game/seedwait.cpp
    src/online/game/seedwait_game.cpp
    src/online/game/grabsync.cpp
    src/online/game/grabsync_game.cpp
    src/online/game/hostctx.cpp
    src/online/game/bossorders.cpp
    src/online/game/bossorders_game.cpp
    src/online/game/est.cpp
    src/online/game/measure.cpp
    src/online/game/pred.cpp
    src/online/game/pred_game.cpp
    src/online/game/reltypes.cpp
    src/online/game/reltypes_game.cpp
    src/online/game/gamesock.cpp
    src/online/game/newmember_game.cpp
    src/online/game/memberlost_game.cpp
    src/online/game/hooks.cpp
    src/online/game/sessions.cpp
    src/online/game/lobby.cpp
    src/online/game/launch.cpp
    src/online/game/linklog.cpp
    src/online/game/steam_session.cpp
    src/online/game/code_session.cpp
    src/online/game/discord_game.cpp
    src/online/discord/discord_rpc.cpp
    src/online/discord/discord_client.cpp
    src/online/game/upnp.cpp
    src/online/game/portmap.cpp
    src/online/game/gateway.cpp
    src/online/game/pipe.cpp
    src/online/game/ctl.cpp
    src/online/game/startup.cpp
)

# OBJECT and never STATIC, an archive drops the REX_EXPORT symbols (and the hooks the generated code
# calls: HodHook_stage_*, ...).
add_library(harmonyrecomp_common OBJECT ${HARMONYRECOMP_HOST_SOURCES})
rexglue_setup_host_library(harmonyrecomp_common)
# toml++ (vendored: the SDK no longer exports it). Its operator"" spelling warns on Clang 22.
target_include_directories(harmonyrecomp_common PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/src/vendor/tomlplusplus")
# the net ports keep the generated statement form and use its macros (harmonyrecomp_pch.h)
target_include_directories(harmonyrecomp_common PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/generated/default")
target_compile_options(harmonyrecomp_common PRIVATE -Wno-deprecated-literal-operator)
if (NOT HOD_OS STREQUAL "windows")   # <windows.h> and <intrin.h> for the behaviour engine's headers (src/hod/platform/wincompat.h)
  target_include_directories(harmonyrecomp_common PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/src/hod/platform/compat")
endif ()

# F5: the behaviour engine (src/hod/behaviour: the HoD proxy's own engine, a byte-identical copy made by HoD Tools'
# tools/recompfork/sync_behaviour.py). Its C libraries are built with tools/hodproxy/build.cmd's flags: Lua 5.4.9 and
# wasm3 as C (Lua errors are longjmps: no C++ unwinding through them), WAMR 2.4.6's AOT runtime (AOT only, software
# bounds checks) with the proxy's own WAMR platform layer (behaviour/wamr/build_wamr.cmd's files and defines).
enable_language(C)
# The encryption of rooms by code (src/online/room/seal_monocypher.cpp): Monocypher 4.0.2 as it comes, BSD-2 or CC0
target_sources(harmonyrecomp_common PRIVATE src/online/room/monocypher/monocypher.c)
if (HOD_OS STREQUAL "windows")
  enable_language(ASM_MASM)
elseif (HOD_WAMR_BUILD)
  enable_language(ASM)
endif ()
set(HOD_BH "${CMAKE_CURRENT_SOURCE_DIR}/src/hod/behaviour/proxy/hodproxy/behaviour")
file(READ "${HOD_BH}/vendor/flags.txt" HOD_W3FLAGS)
string(STRIP "${HOD_W3FLAGS}" HOD_W3FLAGS)
separate_arguments(HOD_W3FLAGS NATIVE_COMMAND "${HOD_W3FLAGS}")
file(GLOB HOD_BH_LUA CONFIGURE_DEPENDS "${HOD_BH}/lua/*.c")
file(GLOB HOD_BH_WASM3 CONFIGURE_DEPENDS "${HOD_BH}/wasm3/*.c")
add_library(hod_bh_lua STATIC ${HOD_BH_LUA})
target_compile_options(hod_bh_lua PRIVATE -O2 -std=c99 -Wno-unused-function -w)
target_compile_definitions(hod_bh_lua PRIVATE _CRT_SECURE_NO_WARNINGS)
add_library(hod_bh_wasm3 STATIC ${HOD_BH_WASM3} "${HOD_BH}/wamr/hod_m3_glue.c")
target_compile_options(hod_bh_wasm3 PRIVATE -O2 -std=c99 -Wno-unused-function -w ${HOD_W3FLAGS})
target_compile_definitions(hod_bh_wasm3 PRIVATE _CRT_SECURE_NO_WARNINGS)
target_include_directories(hod_bh_wasm3 PRIVATE "${HOD_BH}/wasm3")
set(HOD_WAMR "${HOD_BH}/wamr/src/core")
if (HOD_WAMR_BUILD)
add_library(hod_bh_wamr STATIC
    ${HOD_WAMR}/iwasm/common/wasm_application.c ${HOD_WAMR}/iwasm/common/wasm_blocking_op.c
    ${HOD_WAMR}/iwasm/common/wasm_exec_env.c ${HOD_WAMR}/iwasm/common/wasm_loader_common.c
    ${HOD_WAMR}/iwasm/common/wasm_memory.c ${HOD_WAMR}/iwasm/common/wasm_native.c
    ${HOD_WAMR}/iwasm/common/wasm_runtime_common.c
    ${HOD_WAMR}/iwasm/aot/aot_intrinsic.c ${HOD_WAMR}/iwasm/aot/aot_loader.c ${HOD_WAMR}/iwasm/aot/aot_runtime.c
    ${HOD_WAMR}/${HOD_WAMR_RELOC}
    ${HOD_WAMR}/shared/mem-alloc/mem_alloc.c ${HOD_WAMR}/shared/mem-alloc/ems/ems_alloc.c
    ${HOD_WAMR}/shared/mem-alloc/ems/ems_gc.c ${HOD_WAMR}/shared/mem-alloc/ems/ems_hmu.c
    ${HOD_WAMR}/shared/mem-alloc/ems/ems_kfc.c
    ${HOD_WAMR}/shared/utils/bh_assert.c ${HOD_WAMR}/shared/utils/bh_bitmap.c ${HOD_WAMR}/shared/utils/bh_common.c
    ${HOD_WAMR}/shared/utils/bh_hashmap.c ${HOD_WAMR}/shared/utils/bh_leb128.c ${HOD_WAMR}/shared/utils/bh_list.c
    ${HOD_WAMR}/shared/utils/bh_log.c ${HOD_WAMR}/shared/utils/bh_vector.c
    ${HOD_WAMR}/shared/platform/common/memory/mremap.c
    "${HOD_BH}/wamr/${HOD_WAMR_PLATFORM}" "${HOD_BH}/wamr/hod_wamr_glue.c"
    ${HOD_WAMR}/${HOD_WAMR_CALL})
target_compile_options(hod_bh_wamr PRIVATE $<$<COMPILE_LANGUAGE:C>:-O2 -std=gnu99 -ffunction-sections
                       -fdata-sections -w -U_MSC_BUILD "-fmacro-prefix-map=${HOD_BH}/wamr/src=wamr"
                       "-fmacro-prefix-map=${HOD_BH}/wamr/=wamr/">)
target_compile_definitions(hod_bh_wamr PRIVATE
    BH_FREE=wasm_runtime_free BH_MALLOC=wasm_runtime_malloc ${HOD_WAMR_DEFS}
    COMPILING_WASM_RUNTIME_API=1 WASM_DISABLE_HW_BOUND_CHECK=1
    WASM_DISABLE_STACK_HW_BOUND_CHECK=1 WASM_DISABLE_WAKEUP_BLOCKING_OP=0 WASM_ENABLE_AOT=1 WASM_ENABLE_INTERP=0
    WASM_ENABLE_FAST_INTERP=0 WASM_ENABLE_JIT=0 WASM_ENABLE_FAST_JIT=0 WASM_ENABLE_AOT_INTRINSICS=1
    WASM_ENABLE_BULK_MEMORY=1 WASM_ENABLE_EXTENDED_CONST_EXPR=0 WASM_ENABLE_MINI_LOADER=0
    WASM_ENABLE_MULTI_MODULE=0 WASM_ENABLE_QUICK_AOT_ENTRY=1 WASM_ENABLE_SHARED_MEMORY=0 WASM_ENABLE_SHRUNK_MEMORY=1
    WASM_ENABLE_LIBC_BUILTIN=0 WASM_ENABLE_LIBC_WASI=0 WASM_ENABLE_THREAD_MGR=0 WASM_ENABLE_LIB_PTHREAD=0
    WASM_ENABLE_SIMD=0 WASM_ENABLE_REF_TYPES=0 WASM_ENABLE_GC=0 WASM_GLOBAL_HEAP_SIZE=10485760
    WASM_RUNTIME_API_EXTERN= WASM_API_EXTERN=)
target_include_directories(hod_bh_wamr PRIVATE ${HOD_WAMR}/iwasm/aot ${HOD_WAMR}/iwasm/include
    ${HOD_WAMR}/${HOD_WAMR_PLATFORM_DIR} ${HOD_WAMR}/shared/platform/include ${HOD_WAMR}/shared/mem-alloc
    ${HOD_WAMR}/iwasm/common ${HOD_WAMR}/shared/utils)
if (NOT HOD_OS STREQUAL "windows")   # WAMR's .s files hold #ifdef lines and no stack note
  set_source_files_properties(${HOD_WAMR}/${HOD_WAMR_CALL} PROPERTIES COMPILE_OPTIONS "-x;assembler-with-cpp;-Wa,--noexecstack")
endif ()
endif ()
# The host TU (src/hod/behaviour/bh_host.cpp): the engine's headers, wasm3's configuration (it must match the library's)
set_source_files_properties(src/hod/behaviour/bh_host.cpp PROPERTIES
    COMPILE_OPTIONS "${HOD_W3FLAGS};-Wno-unused-function;-Wno-unused-variable;-Wno-unused-but-set-variable;-Wno-deprecated-declarations;-Wno-missing-field-initializers;-Wno-sign-compare;-Wno-unused-parameter"
    INCLUDE_DIRECTORIES "${HOD_WAMR}/iwasm/include;${HOD_BH}/lua;${HOD_BH}/wasm3")
target_link_libraries(harmonyrecomp_common PUBLIC hod_bh_lua hod_bh_wasm3)
if (HOD_WAMR_BUILD)
  target_link_libraries(harmonyrecomp_common PUBLIC hod_bh_wamr)
else ()
  # wasm3 alone runs the WASM mods (bh_host.cpp)
  target_compile_definitions(harmonyrecomp_common PRIVATE HOD_WASM_AOT=0)
endif ()

# GameNetworkingSockets (static), built from source by tools\recompfork\build_gns.py --target in the HoD Tools checkout
# into HARMONYRECOMP_GNS_DIR (set at the top; F7_ONLINE.md §10, F7.1).
set(_hod_gns_files "")
foreach (_hod_lib IN LISTS HOD_GNS_LIBS)
  if (NOT EXISTS "${HARMONYRECOMP_GNS_DIR}/${_hod_lib}")
    message(FATAL_ERROR "${_hod_lib} not found in ${HARMONYRECOMP_GNS_DIR}: run tools/recompfork/build_gns.py "
                        "--target ${HOD_TARGET} (HoD Tools) or set HARMONYRECOMP_GNS_DIR")
  endif ()
  list(APPEND _hod_gns_files "${HARMONYRECOMP_GNS_DIR}/${_hod_lib}")
endforeach ()
target_include_directories(harmonyrecomp_common PRIVATE "${HARMONYRECOMP_GNS_DIR}/include/GameNetworkingSockets")
target_compile_definitions(harmonyrecomp_common PRIVATE STEAMNETWORKINGSOCKETS_STATIC_LINK)
target_link_libraries(harmonyrecomp_common PUBLIC ${_hod_gns_files} ${HOD_SYSTEM_LIBS})

# OpenHoD's version, in version.txt alone: "1.0.0", or "1.0.0-test.24" for a test build. The window's title, the file's properties,
# the log and online show it; HoD Tools reads the same file for openhod.json (tools/recompfork/write_stamp.py).
set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/version.txt")
file(READ "${CMAKE_CURRENT_SOURCE_DIR}/version.txt" OPENHOD_VERSION)
string(STRIP "${OPENHOD_VERSION}" OPENHOD_VERSION)
if (NOT OPENHOD_VERSION MATCHES "^([0-9]+)[.]([0-9]+)[.]([0-9]+)(-test[.]([0-9]+))?$")
  message(FATAL_ERROR "version.txt holds \"${OPENHOD_VERSION}\": it is 1.0.0 for a release, 1.0.0-test.24 for a test build")
endif ()
set(OPENHOD_VERSION_NUMBERS "${CMAKE_MATCH_1},${CMAKE_MATCH_2},${CMAKE_MATCH_3},0")
set(OPENHOD_VERSION_FLAGS 0)
if (CMAKE_MATCH_5)
  set(OPENHOD_VERSION_NUMBERS "${CMAKE_MATCH_1},${CMAKE_MATCH_2},${CMAKE_MATCH_3},${CMAKE_MATCH_5}")
  set(OPENHOD_VERSION_FLAGS 2)   # VS_FF_PRERELEASE
endif ()
target_compile_definitions(harmonyrecomp_common PRIVATE OPENHOD_VERSION="${OPENHOD_VERSION}")
# The ReXGlue SDK's own number, "0.15.0", for the file's properties (in the code: src/version_text.h).
string(REGEX MATCH "^[0-9]+[.][0-9]+[.][0-9]+" OPENHOD_SDK_VERSION "${REXGLUE_VERSION_STRING}")
set(OPENHOD_PRODUCT_VERSION "${OPENHOD_VERSION}")
if (OPENHOD_SDK_VERSION)
  string(APPEND OPENHOD_PRODUCT_VERSION " [ReXGlue ${OPENHOD_SDK_VERSION}]")
endif ()

if (WIN32)
  # The icon and the file's properties, apart from the program: the options meant for its C++ files would reach the resource compiler too.
  enable_language(RC)
  configure_file(src/icon/version.rc.in "${CMAKE_CURRENT_BINARY_DIR}/openhod_version.rc" @ONLY)
  add_library(openhod_icon OBJECT src/icon/openhod.rc "${CMAKE_CURRENT_BINARY_DIR}/openhod_version.rc")
  set_source_files_properties(src/icon/openhod.rc PROPERTIES OBJECT_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/src/icon/openhod.ico")
  add_executable(harmonyrecomp WIN32 src/main.cpp $<TARGET_OBJECTS:openhod_icon>)
elseif (HOD_OS STREQUAL "android")   # an app has no program of its own: SDL's Java side loads this library, calls SDL_main
  add_library(harmonyrecomp SHARED src/main.cpp)
  # A library could have its own functions replaced by another one's, so each call between the recompiled functions
  # would go through a jump table. Bound here, they call each other directly, as in a program.
  target_link_options(harmonyrecomp PRIVATE "LINKER:-Bsymbolic-functions")
  target_link_libraries(harmonyrecomp PRIVATE SDL3::SDL3)   # main.cpp asks it for the app's folder
else ()
  add_executable(harmonyrecomp src/main.cpp)
  if (NOT APPLE)  # an ELF program shows its functions to the modules' ports only when asked to (platform/programexport.h)
    target_link_options(harmonyrecomp PRIVATE "LINKER:--export-dynamic-symbol=openhod_*")
  endif ()
endif ()

if (HOD_OS STREQUAL "android" OR HOD_OS STREQUAL "linux")   # the functions the modules' ports ask the program for are there
  find_package(Python3 COMPONENTS Interpreter QUIET)
  if (Python3_FOUND)
    add_custom_command(TARGET harmonyrecomp POST_BUILD VERBATIM
      COMMAND "${Python3_EXECUTABLE}" "${CMAKE_CURRENT_SOURCE_DIR}/scripts/check_exports.py" "$<TARGET_FILE:harmonyrecomp>")
  else ()
    message(WARNING "No Python: scripts/check_exports.py can't check the program's exports")
  endif ()
endif ()

rexglue_setup_target(harmonyrecomp)
target_link_libraries(harmonyrecomp PRIVATE harmonyrecomp_common)
target_include_directories(harmonyrecomp PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/src/vendor/tomlplusplus")
target_compile_options(harmonyrecomp PRIVATE -Wno-deprecated-literal-operator)
target_compile_definitions(harmonyrecomp PRIVATE OPENHOD_VERSION="${OPENHOD_VERSION}")
# The program's file is OpenHoD.exe (OpenHoD on Linux): src/names.h. The target keeps the project's name, which names the generated code, the
# modules' libraries and, on Android, the game's own library: HoD Tools and the app look for libharmonyrecomp.so.
if (NOT HOD_OS STREQUAL "android")
  set_target_properties(harmonyrecomp PROPERTIES OUTPUT_NAME OpenHoD)
endif ()

if (HOD_OS STREQUAL "android")   # starts the library from a shell, without an app package (tests only)
  add_executable(harmonyrecomp_shell src/android/shell_main.cpp)
  target_link_libraries(harmonyrecomp_shell PRIVATE dl)
  # Without the shared C++ library: were it loaded before the game, its own operator new would stay in use inside it,
  # and the game would free that memory with the SDK's operator delete ("pointer was not made by the host allocator").
  target_link_options(harmonyrecomp_shell PRIVATE -static-libstdc++)
  add_dependencies(harmonyrecomp_shell harmonyrecomp)
endif ()

if (WIN32)
  # Symbol map, to resolve the offsets in crash logs.
  target_link_options(harmonyrecomp PRIVATE "LINKER:/MAP:OpenHoD.map")
  include("${CMAKE_CURRENT_SOURCE_DIR}/cmake/game_dll.cmake")
  openhod_game_dll(harmonyrecomp)
endif ()

# Wide positions in the official DLC bosses' own code (OPENHOD_NETPOS_DESIGN.md §5 in the HoD Tools repo): each port
# file is compiled into its module's DLL target (strong sub_X over the module's weak generated ones), only when the
# player has that DLC and the target exists. Matched case-blind: the target name follows the DLC file's spelling.
set(HOD_DLC_NET_PORTS dll_fcdeath dll_fudokugan dll_fcbigbat dll_fcmedusa dll_fcmummy dll_fcnomi dll_fcfranc
    dll_ryukotsu dll_fcdracula)
get_property(_hod_targets DIRECTORY PROPERTY BUILDSYSTEM_TARGETS)
foreach (_hod_t IN LISTS _hod_targets)
  string(TOLOWER "${_hod_t}" _hod_tl)
  foreach (_hod_m IN LISTS HOD_DLC_NET_PORTS)
    if (_hod_tl STREQUAL "harmonyrecomp_${_hod_m}")
      target_sources(${_hod_t} PRIVATE src/hod/net/dlc/${_hod_m}.cpp)
      target_include_directories(${_hod_t} PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/src")
    endif ()
  endforeach ()
endforeach ()

# can_kick (T-recomp-fork-cankick-port in the HoD Tools repo): each player module's TryJumpKick, its only call of ctrl
# vtable entry 150, as a copy-port (src/hod/chars/gen_cankick_ports.py) compiled into the module's own target (strong
# sub_X over the generated weak one), so the behaviour engine answers can_kick per player with no module word written.
set(HOD_CANKICK_PORTS dllalucard dllaxearmor dllcharlotte dllfuma dlljonathan dlljulius dllmaria dllrichter
    dllshanoa dllsimon dllsoma dllyoko)
foreach (_hod_t IN LISTS _hod_targets)
  string(TOLOWER "${_hod_t}" _hod_tl)
  foreach (_hod_m IN LISTS HOD_CANKICK_PORTS)
    if (_hod_tl STREQUAL "harmonyrecomp_${_hod_m}")
      target_sources(${_hod_t} PRIVATE src/hod/chars/cankick/${_hod_m}.cpp)
    endif ()
  endforeach ()
  # Mechanic groups (T-charmods-mix-mechanics): the state her air charge lands in (src/hod/chars/gen_mech_ports.py)
  if (_hod_tl STREQUAL "harmonyrecomp_dllcharlotte")
    target_sources(${_hod_t} PRIVATE src/hod/chars/mech/dllcharlotte.cpp)
  endif ()
  if (_hod_tl STREQUAL "harmonyrecomp_dllshanoa")  # mods' weapons as glyphs or plain weapons (items/glyphw.h)
    target_sources(${_hod_t} PRIVATE src/hod/chars/shanoa/dllshanoa.cpp)
  endif ()
endforeach ()
# Fixed-step ports inside the game's DLLs (src/hod/ports/fs_f_dllsteps.h): "module port file"
set(HOD_FS_DLL_PORTS "dllshotsoulfcbat fs_f_dllbat" "dllshotsoulfccrow fs_f_dllcrow"
    "dllshotsoulfcghost fs_f_dllghost" "dllshotpskillerfsoul fs_f_dllkillerfish"
    "dll_psgaibon fs_f_dllgaibon" "dll_psukobach fs_f_dllukoback"
    "dllshotpsgaibonsoul fs_g_dllgaibonsoul" "dll_fcdracula fs_g_dlldracula"
    "dllshotpsukobachfire fs_g_dllukofire" "dll_psberrigan fs_g_dllberrigan"
    "dll_fcaxe fs_fall_fcaxe" "dll_fcbonep fs_fall_fcbonep" "dll_fcfranc fs_fall_fcfranc"
    "dll_fclance fs_fall_fclance" "dll_fcmummy fs_fall_fcmummy" "dll_fcnomi fs_fall_fcnomi"
    "dll_fcpanther fs_fall_fcpanther" "dll_fcredskl fs_fall_fcredskl" "dll_fcskl fs_fall_fcskl"
    "dll_fczombi fs_fall_fczombi" "dll_fufugubara fs_fall_fufugubara" "dll_fuhiguruma fs_fall_fuhiguruma"
    "dll_fuhisyouka fs_fall_fuhisyouka" "dll_fukyokotsu fs_fall_fukyokotsu"
    "dll_fuhbsr fs_fall_fuhbsr")
foreach (_hod_t IN LISTS _hod_targets)
  string(TOLOWER "${_hod_t}" _hod_tl)
  foreach (_hod_p IN LISTS HOD_FS_DLL_PORTS)
    separate_arguments(_hod_p)
    list(GET _hod_p 0 _hod_m)
    list(GET _hod_p 1 _hod_f)
    if (_hod_tl STREQUAL "harmonyrecomp_${_hod_m}")
      target_sources(${_hod_t} PRIVATE src/hod/ports/${_hod_f}.cpp)
    endif ()
  endforeach ()
endforeach ()
