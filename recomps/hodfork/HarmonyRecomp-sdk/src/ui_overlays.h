// harmonyrecomp - the in-game UI that stays on ReXGlue v0.14 (phase P4; docs/research/OPENHOD_LAUNCHER_SPEC.md
// §2.3 in the HoD Tools repo). Everything that can be chosen before the game starts is set in the HoD Tools Mod
// Loader, which writes OpenHoD.toml; the game keeps only:
//   F6   a small settings prompt (where the settings are now, and the Compendium's seen entries); it blocks game
//        input while open;
//   F2   the FPS counter (harmony.show_fps, frames from IGraphicsSystem::GetFrameStats);
//   F7   frame rate limit 30 / display rate, for speedruns;
//   F11  fullscreen on and off;
//   notices (toasts), posted from any thread.
// F8a: no Dear ImGui. The F6 prompt, the FPS line and the notices are drawn by the SDK fork's native overlay
// (IUISystem::ShowPrompt, SetCornerText, PostNotice). The keys are SDK hotkeys (IUISystem::AddHotkeys), so each is
// a ui.bind.* setting: ui.bind.harmony, ui.bind.fps, ui.bind.frame_rate, ui.bind.fullscreen. Values changed here
// are written at the runtime layer and saved to the settings file after each change in F6 and when the game exits.
#pragma once

#include <filesystem>
#include <string>

#include <rex/gpu/graphics_system.h>
#include <rex/settings_registry.h>
#include <rex/ui/ui_system.h>

namespace harmony::ui {

// Title-layer defaults the UI needs (OnConfigure): F7 is the 30/60 key here, so the SDK's achievements overlay
// gets no key unless the player binds one.
void ConfigureDefaults(rex::SettingsRegistry& settings);

// Adds the overlays, the FPS line and the notices posted so far. OnInit, with the window open. config_file is where Save
// writes (the file the SDK loaded); empty = never saved.
void Install(rex::ui::IUISystem& ui, rex::gpu::IGraphicsSystem& graphics, std::filesystem::path config_file);

// No more notices or FPS line (a late PostNotice from another thread only logs). OnShutdown.
void Uninstall();

// Saves the runtime-layer settings into the settings file (F11, F6, the console). OnShutdown.
void SaveSettings();

// Shows a notice for `seconds` (any thread). Shown once the HUD is installed; earlier ones wait.
void PostNotice(std::string text, double seconds = 4.0);

// A setting the in-game Graphics page (OPENHOD_GRAPHICS_MENU.md §6) or the game API's settings.set changed: the FPS
// line follows harmony.show_fps. Any thread.
void SettingsChangedInGame();

}  // namespace harmony::ui
