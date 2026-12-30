// harmonyrecomp - the app's own settings (ReXGlue v0.14 settings registry).
//
// v0.8 had flat cvars (show_fps, remap_a, netplay_name, ...). v0.14 settings are scoped: harmony.show_fps,
// remap.a, netplay.name. config_migration.cpp moves old files over; AddAliases keeps the old names working on
// the command line and in the console. Registered by the app in OnConfigure (harmonyrecomp_app.h).
#pragma once

#include <string>

#include <rex/setting.h>
#include <rex/settings_registry.h>
#include <rex/types.h>

#include "save_place.h"  // (kDefault)

namespace harmony {

class HarmonySettings final : public rex::SettingOwner {
 public:
  HarmonySettings() : SettingOwner("harmony") {}

  REX_SETTING(bool, show_fps, false, "Show the FPS counter (toggle with F2)");
  REX_SETTING(bool, check_for_updates, true, "Look for a newer OpenHoD release at start");
  REX_SETTING(std::string, aspect_ratio, "auto",
              "Shape of the game's picture (more or less of the world, never stretched): auto (the window's shape at "
              "start; 1280x800 on a Steam Deck), 16:9, 16:10, 4:3, 21:9, 32:9 or an exact WxH");
  // Read by nothing since 2026-12-14 (the user: no stretching): the HUD always keeps its shape on a non-16:9 picture
  // (widescreen.h). Kept registered so an old settings file loads without warnings.
  REX_SETTING(bool, aspect_ratio_ui_fix, true, "No longer used: the HUD always keeps its shape");
  // Where the stage HUD sits on a picture wider or taller than 16:9 (widescreen.h HudLeftX ...): at the picture's edges
  // or in the middle 16:9 area (the stock places). Read once at start (BackBufferSize). New in 2026-12: an older
  // settings file has no such line and gets the default; a value other than the two is refused (the default stays).
  REX_SETTING(std::string, hud_placement, "edges",
              "Where the stage HUD sits on a picture wider or taller than 16:9: edges (the screen edges) or middle "
              "(the middle 16:9 area). Applies after a restart",
              rex::Allowed("edges", "middle"));
  // OpenHoD on a phone with a camera hole, notch or island in the screen: read by the app before the game starts (HoD
  // Tools' GameActivity.java, PhoneSettings.java), so a change applies at the next start. No effect elsewhere.
  REX_SETTING(std::string, camera_area, "bars",
              "Phones with a camera in the screen: bars (black bars beside it, nothing is covered) or behind (the picture "
              "fills the screen, the HUD keeps clear of the camera). Applies after a restart",
              rex::Allowed("bars", "behind"));
  // OpenHoD: touch controls on a phone (HoD Tools ANDROID_TOUCH_CONTROLS.md). Read by the app (TouchPad.java) before the game
  // starts; registered here so that the game keeps the lines when it writes its settings. No effect elsewhere.
  REX_SETTING(std::string, touch_controls, "auto",
              "Phones: buttons on the screen: auto (while no controller is connected), on or off",
              rex::Allowed("auto", "on", "off"));
  REX_SETTING(rex::f64, touch_size, 1.0, "Phones: size of the buttons on the screen", rex::Range{0.6, 1.6});
  REX_SETTING(rex::f64, touch_opacity, 0.5, "Phones: how solid the buttons on the screen are", rex::Range{0.1, 1.0});
  REX_SETTING(std::string, touch_move, "stick",
              "Phones: what moves the character by touch: stick (where the thumb comes down) or dpad (in a fixed place)",
              rex::Allowed("stick", "dpad"));
  REX_SETTING(bool, touch_tick, true, "Phones: a short vibration when a button on the screen is pressed");
  REX_SETTING(std::string, touch_keys, "auto",
              "Phones: the KEYS button on the screen, for the keyboard keys of mods: auto (while a mod that is on uses some) or off",
              rex::Allowed("auto", "off"));
  // OpenHoD: pictures far outside the screen are left out (src/hod/ports/offscreen.h): faster in levels with very many
  // enemies. Off by default (the user, 2026-12-20): every chapter is drawn as the game does. The Graphics page's row
  // "Skip far sprites"; applies at once.
  REX_SETTING(bool, skip_far_sprites, false,
              "Leave out sprites far outside the screen: faster in levels with very many enemies. Off: all are drawn, as "
              "in the original game");
  // OpenHoD: who hears the playable characters' fighting lines (src/hod/ports/voices.h). This PC only; from the next line on.
  REX_SETTING(std::string, character_voices, "default",
              "Voices of the characters when they fight: default (as in the original game), local (quieter with the distance) or "
              "everywhere (as loud on the whole map)",
              rex::Allowed("default", "local", "everywhere"));
  // OpenHoD: the game's waits for the graphics chip and for a worker's job sleep instead of looking all the time
  // (src/hod/ports/quietwait.h). For comparisons; read at every wait, so it applies at once.
  REX_SETTING(bool, quiet_waits, true,
              "The game sleeps while it waits for the graphics chip, and less heat is made. Off: it looks all the time, as "
              "the original does");
  // OpenHoD: the Monster Compendium lists enemies that were seen but never defeated by name, with 0 defeated
  // (src/hod/bestiary.h ShowSeen). Off: the stock look, an entry is unknown until defeated. Seen is recorded either way.
  REX_SETTING(bool, compendium_seen, false,
              "Monster Compendium: show enemies seen but not yet defeated (by name, 0 defeated)");
  // Where saves (with installed DLC and profiles) and the shader cache live. Read from OpenHoD.toml at
  // start (harmonyrecomp_app.h, ApplyStorageLocations), so a launcher sets them before the game runs.
  // [app] user_root / cache_root in the file, or --user_data_root on the command line, win over these.
  // Not in the file: beside the game, or Documents while this copy's saves are there (save_place.h).
  REX_SETTING(std::string, save_location, harmony::saveplace::kDefault,
              "Saves: install (a user folder beside the game), documents (Documents\\OpenHoD Saves) "
              "or a folder path",
              rex::kInitOnly);
  REX_SETTING(std::string, cache_location, "saves",
              "Shader cache: saves (a cache folder inside the save folder), documents, install (next to the "
              "exe) or a folder path",
              rex::kInitOnly);
  // OpenHoD: Discord Rich Presence and Join (src/online/game/discord_game.h; HoD Tools OPENHOD_DISCORD.md). On, with
  // OpenHoD's own Discord application unless another id is given; read at title launch (a change applies after a restart).
  REX_SETTING(bool, discord_presence, true,
              "Show what you play in Discord and let Discord friends join your friends or public Steam lobby "
              "(in a friends lobby only those who are your Steam friends). Applies after a restart");
  REX_SETTING(bool, discord_mods, true,
              "Discord also names the mods others need to join your room, while they can join it. Applies after a "
              "restart");
  REX_SETTING(bool, discord_codes, false,
              "Discord also offers Join while you play in a room with a room code: anyone who sees your Discord status could "
              "come in. Applies after a restart");
  REX_SETTING(std::string, discord_app_id, "",
              "A Discord application's id (17 to 20 digits) of your own for the presence; empty: OpenHoD's. Applies after "
              "a restart");
};

// Physical button for each game button (controller_remap.cpp, phase P5).
class RemapSettings final : public rex::SettingOwner {
 public:
  RemapSettings() : SettingOwner("remap") {}

  REX_SETTING(std::string, a, "A", "Physical button for the game's A");
  REX_SETTING(std::string, b, "B", "Physical button for the game's B");
  REX_SETTING(std::string, x, "X", "Physical button for the game's X");
  REX_SETTING(std::string, y, "Y", "Physical button for the game's Y");
  REX_SETTING(std::string, lb, "LB", "Physical button for the game's LB");
  REX_SETTING(std::string, rb, "RB", "Physical button for the game's RB");
  REX_SETTING(std::string, lt, "LT", "Physical button for the game's LT");
  REX_SETTING(std::string, rt, "RT", "Physical button for the game's RT");
  REX_SETTING(std::string, back, "Back", "Physical button for the game's Back");
  REX_SETTING(std::string, start, "Start", "Physical button for the game's Start");
  REX_SETTING(std::string, ls, "LS", "Physical button for the game's left stick press");
  REX_SETTING(std::string, rs, "RS", "Physical button for the game's right stick press");
  REX_SETTING(std::string, up, "Up", "Physical button for the game's d-pad up");
  REX_SETTING(std::string, down, "Down", "Physical button for the game's d-pad down");
  REX_SETTING(std::string, left, "Left", "Physical button for the game's d-pad left");
  REX_SETTING(std::string, right, "Right", "Physical button for the game's d-pad right");
};

// The v0.8 LAN lobby's settings. v0.8's netplay is gone (F7 replaced it: src/online and the hod.* settings
// below); the values are only kept, so a player's file loads without warnings.
class NetplaySettings final : public rex::SettingOwner {
 public:
  NetplaySettings() : SettingOwner("netplay") {}

  REX_SETTING(bool, enabled, false, "Online co-op (LAN lobby; not in this build)");
  REX_SETTING(std::string, name, "", "Your name in lobbies");
  REX_SETTING(std::string, ip, "", "Address others reach you on; empty = automatic");
  REX_SETTING(std::string, peers, "", "Other players' addresses, comma separated");
  REX_SETTING(u32, port, 47658, "UDP port of the lobby service");
  REX_SETTING(u32, remote_port, 47658, "UDP port of the other players' lobby service");
  REX_SETTING(u32, search_ms, 1000, "How long to look for lobbies, in ms");
  REX_SETTING(std::string, server, "", "Room server");
  REX_SETTING(bool, public_rooms, true, "List public rooms");
};

// F7.4: online for one start (src/online/game/launch.h). The Mod Loader passes them on the command line
// (--hod.online=... etc.); never written to the settings file. "" = not given (the HOD_* test variables apply).
class OnlineSettings final : public rex::SettingOwner {
 public:
  OnlineSettings() : SettingOwner("hod") {}

  REX_SETTING(std::string, online, "", "Online for this start: off, code-host, code-join, steam-host, steam-join, ip-host, ip-join",
              rex::kNoSave, rex::kInitOnly);
  REX_SETTING(std::string, join, "", "Room code (code-join), Steam lobby id (steam-join) or ip:port#key (ip-join)", rex::kNoSave,
              rex::kInitOnly);
  REX_SETTING(std::string, port, "", "IP listen port (default 47661)", rex::kNoSave, rex::kInitOnly);
  REX_SETTING(std::string, upnp, "", "Ask the router to open the port: true or false (hosts: true)",
              rex::kNoSave, rex::kInitOnly);
  REX_SETTING(std::string, name, "", "Your name in IP games (Steam games use your Steam name)", rex::kNoSave,
              rex::kInitOnly);
  REX_SETTING(std::string, ipjoin, "", "Steam host: also take IP joiners on hod.port (true or false)",
              rex::kNoSave, rex::kInitOnly);
  REX_SETTING(std::string, lobby, "", "Steam host's lobby: friends, private or public (default friends)",
              rex::kNoSave, rex::kInitOnly);
  REX_SETTING(std::string, roomserver, "", "Tests only: another room server for room codes", rex::kNoSave, rex::kInitOnly);
  REX_SETTING(std::string, mods, "", "off: started without HoD Tools, this once without the mods of the last start (src/hod/laststart.h)",
              rex::kNoSave, rex::kInitOnly);
  REX_SETTING(std::string, listen, "", "Take IP joiners only on this IPv4 address of this PC (default: on all of them)",
              rex::kNoSave, rex::kInitOnly);
};

// OpenHoD: how the player plays online, kept in the settings file: the game's Online page (src/online_page.h; HoD Tools
// OPENHOD_ONLINE_PAGE.md §4) and the Mod Loader write them. A start that says nothing about online itself (the hod.*
// settings above, the HOD_* variables) goes by them; tests and direct play never do. Read at each title launch.
class SavedOnlineSettings final : public rex::SettingOwner {
 public:
  SavedOnlineSettings() : SettingOwner("online") {}

  REX_SETTING(std::string, play, "off", "Each start opens a room for others: off, code (by room code), steam or direct (by direct code)",
              rex::Allowed("off", "code", "steam", "direct"));
  REX_SETTING(std::string, name_from, "steam", "Your name in Steam rooms: steam (your Steam name) or own (online.name)",
              rex::Allowed("steam", "own"));
  REX_SETTING(std::string, name, "", "Your own name online, at most 15 bytes; always used outside Steam rooms");
  REX_SETTING(std::string, who, "friends", "Who can join your Steam room: friends, private (invited) or public",
              rex::Allowed("friends", "private", "public"));
  REX_SETTING(bool, steam_direct, false,
              "Steam may also connect you straight to players who allow it too: they can see your internet address. Off: "
              "only through Steam's servers, and nobody sees it");
  REX_SETTING(bool, direct_too, false, "Your Steam room also takes players by direct code");
  REX_SETTING(bool, router, true, "Ask the router to open the port for direct joiners");
  REX_SETTING(u32, port, 47661, "UDP port for direct joiners", rex::Range{1024.0, 65535.0});
};

// OpenHoD direct play for one start (src/hod/play/play_game.h; OPENHOD_LAUNCHER_SPEC.md §3.1): the launcher, the
// Level Editor's Play or a Game-sense kit passes them on the command line (--play.chapter=32 ...); never written to
// the settings file. The game boots straight into that chapter: no logos, title or menus.
class PlaySettings final : public rex::SettingOwner {
 public:
  PlaySettings() : SettingOwner("play") {}

  REX_SETTING(std::string, chapter, "", "Start straight into this chapter: a number, a stage name or a chapter UUID",
              rex::kNoSave, rex::kInitOnly);
  REX_SETTING(std::string, character, "", "The character: an id or a character UUID (default: the title's)",
              rex::kNoSave, rex::kInitOnly);
  REX_SETTING(std::string, difficulty, "", "normal or hard (default: the title's)", rex::kNoSave, rex::kInitOnly);
  REX_SETTING(std::string, save, "",
              "scratch: play on a copy of your save (nothing written to your own; src/hod/play/scratch.h), "
              "real or empty: your save",
              rex::kNoSave, rex::kInitOnly);
};

// All of the app's settings, registered together.
struct AppSettings {
  HarmonySettings harmony;
  RemapSettings remap;
  NetplaySettings netplay;
  OnlineSettings online;
  SavedOnlineSettings saved_online;
  PlaySettings play;
};

// The settings of the running app (null before OnConfigure and after the app is gone).
AppSettings* Settings();
void SetSettings(AppSettings* settings);

// Old flat names of the app's own settings -> their scoped names.
void AddAliases(rex::SettingsRegistry& registry);

}  // namespace harmony
