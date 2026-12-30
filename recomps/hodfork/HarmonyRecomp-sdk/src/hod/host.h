// OpenHoD: the mod host (HoD Map Editor docs/research/RECOMP_FORK_PLAN.md §4, §5; phases F2-F3, ported to
// ReXGlue v0.14 in FORK_SDK_NEWEST.md phase P6).
//
// Called from the app's hooks (harmonyrecomp_app.h, a rex::app::TitleApp):
//   OnConfigure         before the settings file, the environment and the command line apply, and before the input
//                       and audio drivers load: the per-copy options that must act that early (the settings file of
//                       HOD_INSTANCE_DIR, HOD_AUDIO_DEVICE; HOD_PAD is the app's hid.only_pad, P5). Their log lines wait for OnPostSetup;
//   OnPostSetup         (the app's OnInit) the systems run and the log is open, no title loaded yet: log the fork's
//                       identity, read the Mod Loader's inputs (inputs.h), refuse to run beside the HoD proxy, put " - Instance <n>" after the window title;
//   OnTitleLaunch       (each launch) TitleRuntime::Load ran (mounts made, the game's own modules registered), the
//                       main thread not started: lay the mod file layer over game:/update: (files_vfs.h) and register
//                       hodmods\modules.txt (modules.h);
//   OnTitleLaunchEngines after the DLC install and the ids Arm: the behaviour engine and the collision kinds;
//   OnPostLaunchModule  then: logs how many hooks are armed;
//   OnShutdown          logs the bus counters of the hooks that were armed.
//
// The "no effect without mods" rule (§5.1): with no inputs the host mounts, registers and subscribes nothing, so
// every declared hook returns at once and the game's own mounts serve its files. Log lines start with "openhod" (before the OpenHoD rename: "hodfork")
// (Play, the Mod Loader and Game-sense read them).
#pragma once

#include <filesystem>
#include <set>
#include <string>

#include "inputs.h"

namespace rex {
class SettingsRegistry;
}
namespace rex::kernel {
class TitleRuntime;
}

namespace hod::host {

// The mod host's API version (openhod.json "mod_host_api", tools/recompfork/write_stamp.py). 2: phase F3 (the file
// layer, modules.txt, per-copy options, heap options).
inline constexpr int kApiVersion = 2;

// What this build serves beyond its API version (openhod.json "features": tools/recompfork/write_stamp.py reads this
// list from the built tree; the Mod Loader takes mods that need one only from a build that lists it).
// "content-rows": redirect rows into official DLC packages (content:, files_vfs.cpp MountContent), new files too.
// "behaviour": the behaviour engine (F5, src/hod/behaviour: HOD_BEHAVIOUR's Lua and WASM mods); with it the hub
// features its source hooks serve ("boss-rules", "enemy-paths", "gimmick-tags", "menu-icons": HOD_FEATURES, the ids
// the Mod Loader names) and the behaviour.txt lines the synced engine reads ("fields": field lines, spec v0.30;
// "motions": motion lines, bh_basemotions.h). Not listed, so mods needing them stay off: card-icon,
// wide-maps (late hooks).
// "kinds" ... "labels": the engine kinds the Mod Loader writes into HOD_FEATURE_DATA\kinds\ (its ready() names, the
// HoD proxy's marks "hodkinds 1-4", "hodgates 1", "hodboss 1", "hodlabels 1"), read by collision.cpp and the synced
// hiddenwarp.h, bossrules.h and cardicon.h.
// "stage-time": a stage_time block's limits from kinds\stage_time.txt, set by the stage start in source (stagetime.h).
// "survival-arena": mods with a survival_arena block load (the block does nothing any more: "survival-chapters").
// "ids": the identity registry (src/hod/ids, OPENHOD_UUID_CONTENT.md §2): reads hodmods\identity.txt and the packages'
// openhod_ids.json, so the Mod Loader writes them for this build.
// "game-api": the game API in source (src/hod/api: api.toml's functions and events, answered at the drain point;
// openhod.json "game_api" names the versions it serves).
inline constexpr const char* kFeatures[] = {"content-rows", "behaviour",    "boss-rules", "enemy-paths",
                                            "gimmick-tags", "menu-icons",   "fields",     "motions",
                                            "heap-grow",  // heap-grow: the sound and object heaps grow (src/hod/ports/)
                                            "file-table-grow",  // the file table made 16384 records at boot (filetable.h)
                                            "file-table-any",   // ... and it grows while the game runs
                                            // entity-table-grow: the entity handle table grows past 4096 rows in
                                            // place (16384 reserved, entitytable.h)
                                            "entity-table-grow",
                                            // render-lists-grow: the per-frame render command lists x4 (sub-lists
                                            // x8, and chained when full) with a capacity check (renderlists.h)
                                            "render-lists-grow",
                                            // draw-layers-grow: the scene layers hold as many pictures as memory allows
                                            // (drawlayers.h)
                                            "draw-layers-grow",
                                            // chapters-99: chapters 33-99 in source and save (chapters.h) and Select
                                            // a Chapter with a slot per stage (stagelist.h)
                                            "chapters-99",
                                            // online-chapters-99: online lobbies take chapters 33-99 too (the
                                            // unlock tail, chapter_unlocks.h; protocol 3)
                                            "online-chapters-99",
                                            "ids",        "game-api",
                                            "water-hazard",  // water-hazard: water + hazard shapes hurt (collision.cpp)
                                            // collision-stage-shapes: a stage's shape table holds more than the HoD
                                            // proxy's 255 shapes (u16 slots, collshapes.h kMaxStageShapes: 4096, with
                                            // level-tables 65535)
                                            "collision-stage-shapes",
                                            // collision-cell-shapes: kinds 5 per-cell shapes, a room over 16 shapes
                                            // (collshapes.h shape_here, OPENHOD_LIMITS.md §5.3)
                                            "collision-cell-shapes",
                                            // engine kinds (HOD_FEATURE_DATA\kinds\, the HoD proxy's marks by name):
                                            // collision_shapes v1-v4 (collision.cpp), gimmick_tags v1-v2 with
                                            // switched mirrors (hiddenwarp.h), boss_rules with enemy-switch groups
                                            // and stage bosses (bossrules.h), menu_icons + menu_labels (cardicon.h)
                                            "kinds", "kinds2", "kinds3", "kinds4", "gates", "boss", "labels",
                                            "stage-time",  // stage-time: a chapter's own limit (stagetime.h)
                                            // survival-arena: a survival_arena block is known (see survival-chapters)
                                            "survival-arena",
                                            "item-ext-ids",  // item-ext-ids: item ids past a kind's stock range (src/hod/items/items.h)
                                            "layer-tilemap",  // a stage's layers drawn from .tmap tiles (tilemap.h)
                                            // hidden-warp: gimmick_tags' mirrors, boss_rules and enemy_paths answered in
                                            // the game's own code (levelrules.h; boss-rules / enemy-paths / gimmick-tags
                                            // name the Mod Loader's features: no hub chains for them on OpenHoD)
                                            "hidden-warp",
                                            // dlc-module-reuse: an official DLC enemy module reached through a second
                                            // content drive is the loaded module (the SDK's LoadUserModule, pin
                                            // sdk-pin.txt): a stock enemy beside its plain copy shares one module
                                            "dlc-module-reuse",
                                            // clone-ai: base clones' own AI, sprites, gravity and sounds
                                            // (hodmods\baseclones.txt's clone / gravity / opd / sound lines) run in
                                            // source (behaviour/bh_clonesai.h, plan §9g); without it they run as
                                            // their bases
                                            "clone-ai",
                                            // clone-uuids: baseclones.txt's `uuid <name> <uuid>` lines key a clone's
                                            // settings by its UUID (clones.h)
                                            "clone-uuids",
                                            // base-copies-any: any number of copies of base-game enemies and of
                                            // dlcopd lines, and a copy may be any of its package's records
                                            // (<class>.<pp><k>, k of any length: clones.h, dlcvar.h)
                                            "base-copies-any",
                                            // enemy-by-module: behaviour.txt's enemy and shot lines may name a module's
                                            // file in place of a clone slot (behaviour engine, moduleof.h)
                                            "enemy-by-module",
                                            // shots-by-name: a script's shot = name and behaviour.txt's `preload <enemy>
                                            // shot <shot>` work for a shot module without a number of its own (built-in
                                            // id -1), and an enemy has any number of preload lines (items/items_shots.h)
                                            "shots-by-name",
                                            // direct-play: the --play.* boot request and stage.play / restart /
                                            // reload (src/hod/play)
                                            "direct-play",
                                            // last-start: started without HoD Tools it takes the mods of
                                            // its last start from there (hodmods/last_start.json, laststart.h)
                                            "last-start",
                                            // scratch-save: --play.save=scratch plays on a copy of the
                                            // save of the player (src/hod/play/scratch.h; stage.play's save
                                            // field, API 8; no braces in this list: write_stamp reads it)
                                            "scratch-save",
                                            // dlc-variant-names: recoloured DLC variants draw from sprite files of
                                            // their own (hodmods\baseclones.txt's dlcopd lines, dlcvar.h)
                                            "dlc-variant-names",
                                            // wall-turn: enlarged DLC enemy copies turn where a wall stops the
                                            // body (hodmods\baseclones.txt's wallturn lines, wallturn.h)
                                            "wall-turn",
                                            // enemy-runs: a custom enemy's record may have any name; the module it
                                            // runs is in hodmods\baseclones.txt's runs lines (enemyruns.h)
                                            "enemy-runs",
                                            // overlay-layer: hod.overlay's draws and the script debug panel are
                                            // drawn by the SDK's native overlay (behaviour/bh_overlay_layer.h)
                                            "overlay-layer",
                                            // skill-sets: items.json "layouts" give a character 2-16 skill sets,
                                            // switched with skill + the Next skill set button (chars/sets.h)
                                            "skill-sets",
                                            // martial-arts-window: the Martial Arts page keeps every art the
                                            // character can use; its 5 rows scroll (items/martial.h)
                                            "martial-arts-window",
                                            // weapon-categories: the items.json keys weapon_categories / menu_category
                                            // add weapon category pages to the equipment menu (items/wcat.h)
                                            "weapon-categories",
                                            // slot-groups: items.json layouts' "groups" give a mod character extra
                                            // slots that share a stock slot's menu row (chars/groups.h)
                                            "slot-groups",
                                            // char-modules: player modules by UUID: dllh<template> / dllc<TAG> lines with a
                                            // player slot, vt 143/144/152/274/276 answered per player (chars/modules.h)
                                            "char-modules",
                                            // level-events: room_changed / boss_defeated / stage_cleared / gimmick for
                                            // the game API and hod.on, gimmick.trigger (levelevents/levelevents.h)
                                            "level-events",
                                            // replay-uuids: replays name mod content by UUID (an OHRP chunk in
                                            // the header; play/replay_ids.h)
                                            "replay-uuids",
                                            // level-scripts: a behaviour.txt `chapter <n>` line makes the mod a
                                            // level script, run only in that chapter's stages (bh_levelscript.h)
                                            "level-scripts",
                                            // text-keys: mod text by name from kinds\text_keys.txt (ids 0xFFFE0000 |
                                            // row) and the ids with no string logged, in the text lookup's port
                                            // (textkeys.h; game API 12 text.key / text.missing)
                                            "text-keys",
                                            // stores, stores-guard, stores-big: behaviour mods' save data (hod.store,
                                            // the game API's store.get) as the HoD proxy's marks hodstores 1 / 2 / 3:
                                            // stores.txt and the store lines read, the mod_version guard, the 1 MB /
                                            // 16,384-key caps (behaviour/proxy/hodproxy/behaviour/bh_store.h; the save
                                            // root and refused-save writes from bh_host.cpp StoresHostOn). The Mod
                                            // Loader writes stores.txt only for a build that lists them
                                            "stores", "stores-guard", "stores-big",
                                            // weapon-sprites: a non-official character's weapon_sprites like
                                            // (an official UUID) draws its weapons with that character's sprite
                                            // slot (chars/wsprites.h, ports/weapon_art.cpp; no quotes or braces
                                            // in this list: write_stamp reads it)
                                            "weapon-sprites",
                                            // script-values: api 2 behaviour mods, whose scripts get items and
                                            // characters as values or names and never as numbers of this start
                                            // (behaviour/bh_values.h; the engine is bh_values_api.h)
                                            "script-values",
                                            // script-mods-grow: any number of behaviour mods and level scripts;
                                            // HOD_BEHAVIOUR of any length, or @mods.txt for the list in
                                            // <HOD_FEATURE_DATA>\behaviour\mods.txt (bh_loader.h)
                                            "script-mods-grow",
                                            // mod-lists-grow: any number of added skill and item rows, claims, data
                                            // files, spawn and motion lines and scripted characters in one behaviour mod
                                            "mod-lists-grow",
                                            // mod-counts-grow: ... of scripts, binary files, pure functions, handlers,
                                            // timers, damage / attack rules, modifiers and body overrides in one mod
                                            "mod-counts-grow",
                                            // char-data-grow: ... of textures in one mod, and one scripted character's
                                            // rules, borrowed moves, mechanics, motions and commands up to what the game
                                            // has room for
                                            "char-data-grow",
                                            // held-rules-any: ... and any number of held rules, several for one state
                                            // too (behaviour/proxy/hodproxy/behaviour/bh_character.h held_pack).
                                            // Online: protocol 20
                                            "held-rules-any",
                                            // net-values-any: hod.net.send, a script state's enter values, hod.mirror and
                                            // hod.stream take any value (fractions, texts, tables, items), with no fixed
                                            // count a second (behaviour/proxy/hodproxy/behaviour/bh_netval.h). Online:
                                            // protocol 21
                                            "net-values-any",
                                            // script-tables-any: ... and of one mod any number of field lines for an enemy
                                            // and any fields and remaps of a borrowed move (bh_enemies.h, bh_mod.h
                                            // kMaxBorrowFields)
                                            "script-tables-any",
                                            // slot-headers: menu_labels.txt "kinds 2": a header of the equipment list
                                            // for any slot, by a text key (behaviour/proxy/hodproxy/cardicon.h)
                                            "slot-headers",
                                            // spawn-enemy: enemies spawned at run time in mod chapters (Lua
                                            // hod.spawn_enemy, WASM spawn_enemy, game API entity.spawn; behaviour.txt
                                            // spawn lines; online the host SPN message; spawn/spawn.h)
                                            "spawn-enemy",
                                            // stage-orders: a level's script works the doors, levers and lifts its level
                                            // names (Lua hod.switch, hod.switched, the event switched; behaviour.txt object
                                            // lines; stageorder/stageorder.h). Online: protocol 30
                                            "stage-orders",
                                            // stage-blocks: ... and changes blocks (Lua hod.copy_blocks, hod.clear_blocks,
                                            // hod.restore_blocks) in a level drawn from its tiles
                                            "stage-blocks",
                                            // skeletons-go-on: a level's stage goes on when every player is a skeleton
                                            // (skeletons.txt, Lua hod.skeletons_go_on; skeletons/skeletons.h). The Mod
                                            // Loader starts such a level only on a build that lists it
                                            "skeletons-go-on",
                                            // next-chapter: a cleared level leads into another chapter, single player
                                            // (next_chapter.txt, Lua hod.next_chapter; nextchapter/nextchapter.h)
                                            "next-chapter",
                                            // boss-intro-off: a boss_rules.txt bossnopan row is a stage boss the
                                            // stage-start camera does not visit (levelrules/intropan.h). The Mod
                                            // Loader writes such rows only for a build that lists it
                                            "boss-intro-off",
                                            // dlc-by-content: an official DLC is known by what is in it, whatever its
                                            // file or folder is called; one that is there twice counts once
                                            // (ids/officialdlc.h, dlc.cpp). HoD Tools offers the right names then
                                            "dlc-by-content",
                                            // enemy-info: a script asks what an enemy is and how big (Lua
                                            // hod.enemy_info, WASM enemy_info; behaviour/bh_enemyinfo.h)
                                            "enemy-info",
                                            // enemy-grab: a script grabs, rides, throws and releases enemies (Lua
                                            // hod.grab and its family, WASM grab, the events grabbed .. grab_end;
                                            // behaviour/bh_grab.h)
                                            "enemy-grab",
                                            // grab-things: ... and the game's own breakable things: candles, lamps, urns,
                                            // clocks (Lua hod.things, WASM things; grab/grab_game.h)
                                            "grab-things",
                                            // quit-stage: Quit Stage in the START menu of a stage, and its
                                            // Exit Game as Return to Titlescreen (ports/sysmenu.h,
                                            // quitstage/quitstage.h)
                                            "quit-stage",
                                            // online-page: the game's Online page (ports/online_page_game.cpp) and the
                                            // saved online.* settings, which a plain start goes by (online/game/launch.h).
                                            // The Mod Loader reads and writes them only for a build with it
                                            "online-page",
                                            // room-codes: rooms by a room code, over Cloudflare (online/room;
                                            // --hod.online=code-host/code-join, online.play = "code")
                                            "room-codes",
                                            // skill-shots: a copy of one of the skills of the game fires the shot
                                            // of the original with its own power (items.json shot_of for skills:
                                            // items/shotcopies.h)
                                            "skill-shots",
                                            // skill-rows: the dark magic, spirits and beasts of a package are found like its
                                            // glyphs, so a character can own, equip and cast them (items/packrows.h)
                                            "skill-rows",
                                            // copies-cast-as: the module of a character casts a copy as its original: its motion,
                                            // and a shot tied to the cast ends with it (items/castas.h)
                                            "copies-cast-as",
                                            // boss-rooms: kinds\boss_rooms.txt: a level's boss rooms seal their doors
                                            // for the fight and run their end (bossroom/bossroom.h; game API 14
                                            // boss_room, hod.on boss_room). The Mod Loader writes the file only for
                                            // a build that lists it
                                            "boss-rooms",
                                            // music-zones: kinds\music_zones.txt: a level's music zones checked by
                                            // the stage update and switched by the game's own switch in source
                                            // (musiczones.h). The Mod Loader writes the file only for a build that
                                            // lists it, and then gives the Lua script no zones
                                            "music-zones",
                                            // char-mechanics: a character's mechanics list in its behaviour data
                                            // (mechanic groups of other templates: their triggers, capability bits
                                            // and activity answers; behaviour/proxy/hodproxy/charhost_mech.h,
                                            // chars/mech/active.h). A build without it ignores the list. No quotes
                                            // or braces in this list: write_stamp reads it
                                            "char-mechanics",
                                            // shared-package: the table builder reads a package with many mods'
                                            // characters and items, each entry's owner (ids/registry.h; the Mod
                                            // Loader's format 2 mods need it).
                                            "shared-package",
                                            // item-table: items of openhod_items.json draw with their own icon and weapon
                                            // art, and game_characters of openhod_ids.json is applied (items/icons.h,
                                            // items/weapon_files.h, chars/equip.h).
                                            "item-table",
                                            // mod-loot: its chest and drop lists are applied (items/loot_game.h).
                                            "mod-loot",
                                            // select-voice: a mod character's voice on Character Select comes from
                                            // select_voice in its package's mod.json, script or not
                                            // (chars/selvoice.h). The Mod Loader then gives scripts none
                                            "select-voice",
                                            // char-art-names: a mod character's menu pictures are also found as
                                            // data/menu/chara/c(TAG)_(kind).dds, which fits every slot of the game's
                                            // record (chars/select.h OwnArtPath). The Mod Loader then writes only those
                                            "char-art-names",
                                            // glyph-weapons: a mod weapon on Shanoa is a glyph (the items.json key
                                            // glyph, or by its row) or a plain weapon that thrusts (items/glyphw.h)
                                            "glyph-weapons",
                                            // level-tables: no counts in the levels' kind files: boss_rules,
                                            // gimmick_tags, enemy_paths (points of a path too), boss_rooms, music_zones
                                            // and collision_shapes keep every row of every installed chapter, a gate id
                                            // goes to 65535, and a bad row is left out alone (levelrules/kindrows.h). A
                                            // build without it ignores a whole file over its counts: the Mod Loader
                                            // keeps to those there. Online: protocol 7 (online/mesh/mesh.h)
                                            "level-tables",
                                            // wide-placements: a level over 512 cells a side says where its placements
                                            // stand in 32 bits, in a second table of its stage file; rows of its kind
                                            // files and music zones reach as far (wideplace/wideplace.h)
                                            "wide-placements",
                                            // wide-text-banks: a text id names the bank of any package number, 64 and up
                                            // with the two upper bits of its group (ports/textbank.h). The Mod Loader then
                                            // gives packages 64-99 ids of their own text
                                            "wide-text-banks",
                                            // chapters-any: any number of chapters: chapter and package numbers of
                                            // any size, as many stages as memory allows, in the lists, saves, online
                                            // (protocol 25) and names (ids/pkgname.h, ports/packages.h, chars/
                                            // current.h kChapter / kStage). The tools' ends at 99 are gone with it
                                            "chapters-any",
                                            // no-download-content: the main menu and the START menu of a stage have
                                            // no Download Content row (ports/mainmenu.h, ports/sysmenu.h).
                                            // The main menu has no Storage Device row
                                            // either; its row numbers stay, 6 and 7 are skipped
                                            "no-download-content",
                                            // no-leaderboards: neither menu has a Leaderboards row: five rows in
                                            // a stage, four in a replay; the main menu skips its row 2 too
                                            "no-leaderboards",
                                            // no-live-party: "Xbox LIVE Party" is gone (ports/no_live_party.cpp): the
                                            // Multiplayer page has two rows, the team lobby's invite list one, row 0
                                            "no-live-party",
                                            // script-enemies: enemies that are only data and a script, read from a
                                            // package's openhod_enemies.json, format 1, with shots, attack boxes,
                                            // sounds and bosses (scriptenemy/kinds.h). HoD Tools installs such a
                                            // level only on a build with it
                                            "script-enemies",
                                            // enemy-shot-fall: a script enemy's own shot may have "gravity" (it falls) and
                                            // "power" (times its enemy's attack), "slower", "harmless" and "chase" (it
                                            // stops, waits and comes after a player); its script may let one hang in the
                                            // air first (me:shoot_later). HoD Tools installs a level with such a
                                            // shot only on a build with it
                                            "enemy-shot-fall",
                                            // enemy-shot-brakes: a script enemy's own shot may have "keeps_ahead": it brakes evenly ahead,
                                            // up and down it goes by its gravity alone
                                            "enemy-shot-brakes",
                                            // enemy-shot-struck: ... and "struck": whether a player's weapon strikes it away
                                            // (before, and left out: as "hit" says for his body)
                                            "enemy-shot-struck",
                                            // enemy-attack-element: a script enemy's shots ("element"), its body ("touch_element") and its
                                            // attack boxes ("attack_element") may be of kinds of the game: fire, ice, poison .. (before: a
                                            // shot slashes, the rest is of no kind). HoD Tools installs a level with such an enemy only on a
                                            // build with it
                                            "enemy-attack-element",
                                            // enemy-shot-ends-with-enemy: a script enemy's own shot may have "ends_with_enemy": it is gone when
                                            // its enemy is beaten or gone (before, and left out: it goes on)
                                            "enemy-shot-ends-with-enemy",
                                            // enemy-lets-go: a script enemy may let go others with a life of their own ("lets_go", me:let_go,
                                            // me:let_go_alive; spawn/letgo.h). HoD Tools installs a level with such an enemy only on a
                                            // build with it
                                            "enemy-lets-go",
                                            // enemy-ends-with-parent: ... and "ends_with_parent" in a row of it: the child dies with its
                                            // parent. HoD Tools installs a level with such a row only on a build with it
                                            "enemy-ends-with-parent",
                                            // enemy-hangs: a script enemy's kind may say "hangs": it starts in the air where the level put it
                                            // (before, and left out: on the floor when one is near under it, else some 100 pixels lower).
                                            // HoD Tools writes it only for a build with it
                                            "enemy-hangs",
                                            // enemy-parts: a script enemy may have more bodies of its own that its script moves, each with a box
                                            // and HP ("parts", me:part_move, me:part_hp ...; scriptenemy/brain.h Parts). Every PC moves
                                            // them itself; blows on them are told (online/game/enemyblows.h)
                                            "enemy-parts",
                                            // enemy-death-anim: every script enemy but a boss may have "death_anim", one of its animations
                                            // shown once when it dies (before: only a thing, below; an enemy with it was left out).
                                            // HoD Tools installs a level with such an enemy only on a build with it
                                            "enemy-death-anim",
                                            // maker-objects: such an enemy may be a level's own thing (a barrel, a
                                            // table): "object" and "death_anim" in openhod_enemies.json,
                                            // hod.enemy_info's "object", hod.pick_up_hint, hod.break_thing. HoD Tools' "Object to throw or break"
                                            "maker-objects",
                                            // base-copies-lua: a copy of a base-game enemy may have its AI in Lua, in its clone
                                            // line of baseclones.txt (behaviour/bh_clonescript.h)
                                            "base-copies-lua",
                                            // dlc-copies: a copy of a DLC enemy needs no module of its own: it runs on the
                                            // official one, its script, gravity, sounds, pictures and boss setting in a
                                            // dlccopy line of baseclones.txt (scriptenemy/dlccopy.h)
                                            "dlc-copies",
                                            // big-bosses-together: different ones of The Count, Beelzebub, Legion
                                            // and Ryukotsuki, and copies of them, can be in one stage: their modules
                                            // are built for one address, and the second one is moved (scripts/build.py
                                            // MOVABLE)
                                            "big-bosses-together",
                                            // mod-shots: a mod's shots are data and OpenHoD's own code, read from a
                                            // package's openhod_shots.json, format 1 (scriptenemy/modshots.h). HoD Tools
                                            // turns such a mod on only on a build with it
                                            "mod-shots",
                                            // char-layouts-any: a character's layout ("layouts" of items.json) has any
                                            // number of slot groups, up to 65535 slots a group and 65535 skill sets
                                            // (chars/groups.h, sets.h). A build without it leaves out a layout past
                                            // 8, 16 and 16: the Mod Loader says so there. Online: protocol 15
                                            "char-layouts-any",
                                            // char-looks: openhod_looks.json of a package adds entries to the characters'
                                            // color pickers (chars/looks.h). Online: protocol 16
                                            "char-looks",
                                            // custom-palettes: palettes made in the game, saved in chunk OHPL and worn
                                            // as looks of version 8 (chars/palette.h); their colors go to the other
                                            // players (online/game/palsync.h) and into replays (block OHRC,
                                            // play/replay_ids.h). Online: protocol 19
                                            "custom-palettes",
                                            // char-casts: a character's cast groups (casts of other templates on its
                                            // skill button: the router of its states 23 and 25, entries 112 and 283,
                                            // a donor's own setState and TryHurt, the reset before a forced state and
                                            // the held Hellfire's level; behaviour/proxy/hodproxy/charhost_cast.h,
                                            // items/hellfire.h). A build without it ignores them: the Mod Loader keeps
                                            // a mod that has them off there
                                            "char-casts",
                                            // char-arts: a character's command groups (weapon skills and martial arts
                                            // of other templates, by their typed input: the port of the command step
                                            // sub_82449A40, chars/commands_game.cpp). A build without it ignores them:
                                            // the Mod Loader keeps a mod that has them off there
                                            "char-arts",
                                            // mod-match: an online host refuses a player whose game mods that affect
                                            // others are not its own (kinds\mod_match.txt, online/mesh/modmatch.h)
                                            "mod-match",
                                            // survival-end: the script of a level ends a Survival round, by the scores or by
                                            // points of its own (Lua hod.end_survival; quitstage/quitstage.h), and
                                            // hod.net.send works for a player who is dead. Online: protocol 32
                                            "survival-end",
                                            // saves-beside: without harmony.save_location the saves are beside the
                                            // game (src/save_place.h); a build without it: in Documents
                                            "saves-beside",
                                            // sound-everywhere: a script plays a cue with no place, as loud all over
                                            // the map (Lua and WASM hod.sound_everywhere, bh_sound.h)
                                            "sound-everywhere",
                                            // character-voices: harmony.character_voices, who hears the characters'
                                            // fighting lines: default, local, everywhere (ports/voices.h)
                                            "character-voices",
                                            // survival-chapters: Survival's chapter is chosen in the game's own menus,
                                            // the levels with a Survival layout beside the game's stage; the host's
                                            // for all online (survivalarena.h). Protocol 33
                                            "survival-chapters",
                                            // survival-camera: a hold row of kinds\boss_rooms.txt: in Survival the
                                            // view is held to that room (bossroom/bossroom.h). A build without it
                                            // leaves out the row; the Mod Loader writes it only for one that lists it
                                            "survival-camera"};

enum class State {
  kStock,     // no Mod Loader inputs: nothing to do
  kInputs,    // inputs found: the host acts on the ones this build serves
  kOffProxy,  // the HoD proxy (dxgi.dll) is next to the exe: the host stays off so nothing is hooked twice
};

// settings: the app's registry. Sets app.config_file to <HOD_INSTANCE_DIR>\OpenHoD.toml when that is set (the
// title layer: a --app.config_file on the command line still wins).
void OnConfigure(rex::SettingsRegistry& settings);
void OnPostSetup(const std::string& version, bool title_update);
void OnTitleLaunch(rex::kernel::TitleRuntime& title);
// Then, after the DLC packages are installed and the ids registry is armed (harmonyrecomp_app.h): the behaviour engine
// (its mods load here, so hod.mod_characters sees the packages' declarations) and the collision kinds after it.
void OnTitleLaunchEngines(rex::kernel::TitleRuntime& title);
void OnPostLaunchModule();
void OnShutdown();

// The lower-case file names ("dll_ab123.dll") of the modules OnTitleLaunch registered from hodmods\modules.txt this
// launch, for the DLC check (dlc.cpp CodeCovered): their libraries are not in the exe folder.
std::set<std::string> RegisteredModuleFiles();

State CurrentState();
const Inputs& CurrentInputs();

// The game socket's port option (HOD_GAME_PORT / game_port): -1 off, 0 any free port, else the port 49000 binds.
// Unused since F7: the game's sockets are virtual (src/online/game/gamesock.cpp); the link port is HOD_PORT.
int GamePortBase();

// " - Instance <n>" when HOD_INSTANCE / instance is 1-6, else "". Valid from OnConfigure on.
std::string WindowTitleSuffix();

// The SDK library whose build the Mod Loader's modules must name ("runtime <file> <stamp> <size>" in modules.txt):
// on v0.14 the module libraries link rexkernel.dll, rexppc.dll and rexbase.dll, and rexkernel.dll loads them
// (ReXRegisterModule / ReXGetModuleImage), so its PE stamp names the build. (v0.8 builds named rexruntime.dll.)
// Off Windows the library's build id does (platform/librarybuild.h).
#if defined(_WIN32)
inline constexpr const char kRuntimeLibrary[] = "rexkernel.dll";
#elif defined(__APPLE__)
inline constexpr const char kRuntimeLibrary[] = "librexkernel.dylib";
#else
inline constexpr const char kRuntimeLibrary[] = "librexkernel.so";
#endif

// The state for given inputs and proxy (the unit test checks it).
inline State Decide(const Inputs& inputs, ProxyState proxy) {
  if (proxy == ProxyState::kOurs) return State::kOffProxy;
  return inputs.Empty() ? State::kStock : State::kInputs;
}

}  // namespace hod::host
