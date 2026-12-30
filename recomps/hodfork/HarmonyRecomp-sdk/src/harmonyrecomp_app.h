// harmonyrecomp - the app: a ReXGlue v0.14 TitleApp.
//
// Ported from the v0.8 rex::ReXApp (FORK_SDK_NEWEST.md section 7, P3). The F6 menu, F2 FPS counter, F7 30/60,
// F11, notices, crash log and update check come back in P4. Button remapping and the per-copy pad are P5
// (controller_remap.h); HoD Tools sets them, the game has no remap screen. Online is F7 (src/online, F7_ONLINE.md).

#pragma once

#include <cstdlib>
#include <filesystem>
#include <memory>
#include <optional>
#include <string>
#include <system_error>
#include <utility>
#include <vector>

#include <rex/app/title_app.h>
#include <rex/filesystem/file_system_provider.h>
#include <rex/gpu/driver_fallback.h>
#include <rex/gpu/frame_picture.h>
#include <rex/hid/input_system.h>
#include <rex/hid/pad.h>
#include <rex/kernel/title_paths.h>
#include <rex/kernel/title_runtime.h>
#include <rex/xam/language.h>
#include <rex/logging/log_category.h>
#include <rex/path_settings.h>
#include <rex/platform/file.h>
#include <rex/platform/locale.h>
#include <rex/result.h>
#include <rex/setting.h>
#include <rex/settings_registry.h>
#include <rex/xam/achievement_manager.h>
#include <rex/xam/content_manager.h>

#include "config_migration.h"  // also includes toml++
#include "crash_log.h"
#include "driver_notice.h"
#include "memory_cap.h"
#include "names.h"
#include "version_text.h"
#include "title_update.h"
#include "controller_remap.h"
#include "dlc.h"
#include "game_fixes.h"
#include "icon/window_icon.h"
#include "hod/api/api_game.h"
#include "hod/behaviour/bh_host.h"
#include "hod/host.h"
#include "hod/inputs.h"  // (ProcessEnv)
#include "hod/bestiary.h"
#include "hod/bosscopy.h"
#include "hod/clones_game.h"
#include "hod/bestiary_seen.h"
#include "hod/grab/grab_game.h"
#include "hod/away/away_game.h"
#include "hod/quitstage/quitstage_game.h"
#include "hod/sound/feed.h"
#include "hod/spawn/spawn_game.h"
#include "hod/stageorder/stageorder_game.h"
#include "hod/ids/ids_game.h"
#include "hod/chars/chars_game.h"
#include "hod/chars/select_game.h"
#include "hod/chars/selvoice_game.h"
#include "hod/chars/groups_game.h"
#include "hod/chars/looks_game.h"
#include "hod/chars/table_build.h"
#include "hod/items/items_replay.h"
#include "hod/laststart.h"
#include "hod/items/items_save.h"
#include "hod/levelrules/stagekind.h"
#include "hod/ports/chapter_music.h"
#include "hod/ports/drawlayers.h"
#include "hod/ports/framestep.h"
#include "hod/ports/offscreen.h"
#include "hod/ports/voices.h"
#include "hod/ports/quietwait.h"
#include "hod/ports/spriteweight.h"
#include "hod/ports/form_title.h"
#include "hod/ports/guestroom.h"
#include "hod/ports/listchain.h"
#include "hod/ports/objheap.h"
#include "hod/ports/scratch.h"
#include "hod/ports/soundheap.h"
#include "hod/ports/soundcues.h"
#include "hod/ports/soundlists.h"
#include "hod/ports/savefile.h"
#include "hod/ports/savefile_game.h"
#include "hod/chars/sets_game.h"
#include "hod/ports/page_types.h"
#include "hod/platform/longpaths.h"
#include "hod/picture.h"
#include "hod/scriptenemy/body.h"
#include "hod/scriptenemy/dlccopy.h"
#include "hod/texts.h"
#include "hod/shader_arc_game.h"
#include "hod/softpad/driver.h"
#include "hod/test_keys.h"
#include "hod/touchpad/touchpad.h"
#include "online/game/countsync_game.h"
#include "online/game/netlib_game.h"
#include "online/discord/discord_rpc.h"
#include "online/game/discord_game.h"
#include "online/game/game.h"
#include "online/game/pred_game.h"
#include "hod/nextchapter/nextchapter_game.h"
#include "hod/play/play_game.h"
#include "online/game/chain_game.h"
#include "online/game/chsync_game.h"
#include "hod/play/replay_ids_game.h"
#include "hod/play/scratch.h"
#include "save_place.h"
#include "saves.h"
#include "settings.h"
#include "ui_overlays.h"


class HarmonyrecompApp : public rex::app::TitleApp {
 public:
  // (ReXGlue 0.15: TitleApp takes the generated RecompiledModule, whose PPCImage carries the section digest the
  //  runtime checks the game executable against: generated/default/harmonyrecomp_init.h)
  HarmonyrecompApp() : TitleApp(harmony::names::kApp, GetRecompiledModule()) {}
  ~HarmonyrecompApp() override { harmony::SetSettings(nullptr); }

 protected:
#if defined(__ANDROID__)
  // A test run from a shell (src/android/shell_main.cpp) has no window, sound or pad: SDL needs the Java side of an app.
  rex::AppSysRequirements GetRequirements() const override {
    auto needs = TitleApp::GetRequirements();
    const char* none = std::getenv("HOD_NO_WINDOW");
    if (none && *none == '1') needs.ui = needs.audio = needs.input = false;
    return needs;
  }
#endif

  // The input driver of a test start (hod/softpad/driver.h); nothing in any other start. On a phone also the touch
  // controls' (hod/touchpad/touchpad.h).
  void OnRegisterModules(std::vector<rex::IModule*>& modules) override {
    TitleApp::OnRegisterModules(modules);
    hod::softpad::Register(modules);
#if defined(__ANDROID__)
    hod::touchpad::Register(modules);
#endif
  }

  // Before the config file, the environment and the command line apply: register the app's settings, move a
  // v0.8 settings file to the v0.14 names, and set this title's defaults (the title layer: the player's
  // file and the command line still win).
  rex::Result<void> OnConfigure(rex::SettingsRegistry& settings) override {
    REX_TRY_VOID(TitleApp::OnConfigure(settings));
    REX_TRY_VOID(settings.Register(settings_.harmony));
    REX_TRY_VOID(settings.Register(settings_.remap));
    REX_TRY_VOID(settings.Register(settings_.netplay));
    REX_TRY_VOID(settings.Register(settings_.online));
    REX_TRY_VOID(settings.Register(settings_.saved_online));
    REX_TRY_VOID(settings.Register(settings_.play));
    harmony::SetSettings(&settings_);
    harmony::AddAliases(settings);

    // OpenHoD: per-copy options that act before the settings file, the input and the audio drivers
    // (HOD_INSTANCE_DIR's settings file, HOD_AUDIO_DEVICE; src/hod/host.h).
    hod::host::OnConfigure(settings);
    // The window's title from the first moment on: the SDK gives it one of its own only when there is none. Never saved.
    REX_TRY_VOID(settings.SetText(rex::SettingLayer::kTitle, "ui.title",
                                  harmony::names::Title(OPENHOD_VERSION, OPENHOD_SDK_VERSION) + hod::host::WindowTitleSuffix()));
    REX_TRY_VOID(MigrateConfig(settings));
    harmony::ui::ConfigureDefaults(settings);

    using rex::SettingLayer;
    // The full game, not the trial (v0.8 shipped license_mask = 1 in its settings file).
    REX_TRY_VOID(settings.SetText(SettingLayer::kTitle, "kernel.license_mask", "1"));
    // v0.8 started in a window; v0.14's default is fullscreen.
    REX_TRY_VOID(settings.SetText(SettingLayer::kTitle, "ui.fullscreen", "false"));
    // No cap on the title's memory: big stages load (memory_cap.h).
    REX_TRY_VOID(harmony::RemoveMemoryCap(settings));
    // Pads keep working without window focus (Game-sense drives covered test windows; FORK_SDK_NEWEST.md 6.2).
    REX_TRY_VOID(settings.SetText(SettingLayer::kTitle, "hid.background_input", "true"));
    // Sample textures as the older SDKs did: the console-exact fetches cost 4-9 % GPU time at 2x
    // (work/vulkan_a3/A3_RESULT.md in the tools repository).
    REX_TRY_VOID(settings.SetText(SettingLayer::kTitle, "gpu.xenos.exact_texture_fetch", "false"));
    // DXT textures with the console's colours where the card has plenty of memory of its own, else packed (the Graphics
    // page's "Texture colors"; HoD Tools T-recomp-fork-vulkan-texture-memory).
    REX_TRY_VOID(settings.SetText(SettingLayer::kTitle, "gpu.xenos.block_colors", "auto"));
#if defined(__ANDROID__)
    // Qualcomm's own driver sends a warning (VKDBGUTILWARN003) for about every drawing pass, some 590 a second on a
    // Galaxy Z Fold4, without any validation layer: each was put together, written and flushed on the graphics thread, and
    // the log grew by 15 MB a minute. Without a messenger the driver has nobody to send them to. To look for a Vulkan fault,
    // set this to true (validation needs it too).
    REX_TRY_VOID(settings.SetText(SettingLayer::kTitle, "gpu.vulkan.log_debug_messages", "false"));
#endif
#ifdef _WIN32
    // The player's choice of Vulkan falls back to Direct3D 12 when it fails (rex/gpu/driver_fallback.h, HoD Tools
    // OPENHOD_VULKAN_PLAN.md A.5 "A6"), and Vulkan is there for a PC where Direct3D 12 can't start, also as the default.
    // Game-sense kits set it to "", so a test can't pass on the other driver.
    REX_TRY_VOID(settings.SetText(SettingLayer::kTitle, "gpu.driver_fallback", "d3d12,vulkan"));
#endif
    // Every pad controls player 1, as v0.8's merge_controllers (default on) did: HoD reads one pad, user 0's.
    // v0.14 gives each pad the user of its XInput slot, so a pad on slot 1 (a second or virtual pad already
    // holding slot 0) was ignored at the title. ApplyInputDefaults sets hid.drivers and hid.shared_pads=true
    // there; the per-copy pad (HOD_PAD -> hid.only_pad) wins over shared_pads.
    // A test start by Game-sense: its software pads are the only pads (hod/softpad/driver.h). Before HOD_PAD, whose "<n>f"
    // has the last word on background_input.
    hod::softpad::Configure(settings, migration_notes_);
    harmony::ApplyInputDefaults(settings, migration_notes_);
#if defined(__ANDROID__)
    if (!hod::softpad::On()) hod::touchpad::Configure(settings, migration_notes_);
#endif
    ApplyStorageLocations(settings);
    return rex::Ok();
  }

  // The systems run and the log is open.
  rex::Result<void> OnInit() override {
    REX_TRY_VOID(TitleApp::OnInit());
    openhod::SetWindowIcon();
    online::game::pred::SetAudio(&GetAudio());  // (R1 step 6: the stage-load audio underrun measurement)
    for (const auto& note : migration_notes_) {
      REXLOG_INFO("[config] {}", note);
    }
    if (!migration_error_.empty()) {
      REXLOG_ERROR("[config] {}", migration_error_);
    }
    // OpenHoD's own texts follow the game's language: the console language the game asks for (hod/texts.h). 0 is the host's,
    // found as the SDK finds it for the game (it does so only after OnTitleLaunch, too late for the first texts).
    SetTextLanguage(&GetUI());
    if (config_unreadable_) {
      GetUI().ShowMessage(rex::MessageType::kWarning, hod::texts::Say(hod::texts::Msg::kSettingsUnreadableTitle),
                          hod::texts::Say(hod::texts::Msg::kSettingsUnreadable,
                                          {migration_error_, PathText(REX_PATHS().user_root.Get())}));
    }
    if (!hod::platform::LongPathsOn()) {  // (Windows before 10 1607; main.cpp turns them on elsewhere)
      REXLOG_WARN("[paths] this Windows opens no file whose full path has {} or more characters",
                  hod::platform::kShortPathChars);
    }
    auto& paths = GetTitleRuntime().GetTitlePaths();
    if (paths.game_root.Get().empty()) {
      if (const auto found = FindGameRoot(); !found.empty()) {
        // (the command-line layer, never saved: an empty game_root = "" in the file holds the layer below it)
        REX_TRY_VOID(paths.game_root.Set(rex::SettingLayer::kCommandLine, found));
      }
    } else if (const auto set_root = paths.game_root.Get(); IsStaleGameFolder(set_root)) {
      // A game_root from the settings (often migrated from v0.8's game_data_root) whose folder moved or lost
      // default.xex: use the one found next to the exe for this run instead of not starting. Set at the
      // command-line layer, which SettingsRegistry::Save never writes: the player's file keeps its value.
      if (const auto found = FindGameRoot(); !found.empty()) {
        REXLOG_WARN("[config] title.game_root {} has no default.xex; using {}", PathText(set_root), PathText(found));
        REX_TRY_VOID(paths.game_root.Set(rex::SettingLayer::kCommandLine, found));
      }
    }
    // With title update 2 the game reads its updated files from the update: device (data/player, data/text,
    // ...). build.py copied them over the game data, next to default.xexp, so update: is the game folder too.
    // The loader applies default.xexp and the *.dllp patches on its own.
    const auto game_root = paths.game_root.Get();
    if (game_root.empty()) {
      // Started without HoD Tools and no assets\ next to the exe (OPENHOD_LAUNCHER_SPEC.md §4): say so instead of
      // failing silently at the launch.
      GetUI().ShowMessage(rex::MessageType::kError, hod::texts::Say(hod::texts::Msg::kNoDataTitle),
                          hod::texts::Say(hod::texts::Msg::kNoData));
    }
    // An install whose update lies in a folder of its own (HoD Tools before 2026-12-26 made such ones): over the game, for this run.
    if (const auto update = paths.update_root.Get(); harmony::LayUpdateOver(game_root, update, paths.game_vfs_overlay.Get())) {
      REX_TRY_VOID(paths.game_vfs_overlay.Set(rex::SettingLayer::kCommandLine, std::filesystem::absolute(update)));
      REXLOG_INFO("[config] title update 2 is in its own folder {}: laid over the game's files", PathText(update));
    }
    title_update_ = harmony::TitleUpdateApplied(game_root, paths.game_vfs_overlay.Get());
    if (title_update_ && paths.update_root.Get().empty()) {
      REX_TRY_VOID(paths.update_root.Set(rex::SettingLayer::kCommandLine,
                                         harmony::HoldsTitleUpdate(game_root) ? game_root : paths.game_vfs_overlay.Get()));
    }
    REXLOG_INFO("{} (game {}, user data {})", OPENHOD_VERSION_TEXT,
                game_root.empty() ? std::string("not found") : PathText(game_root),
                PathText(REX_PATHS().user_root.Get()));
    harmony::saves::SetUserDataRoot(REX_PATHS().user_root.Get());
    // OpenHoD: started without HoD Tools, the mods of the last start from there (src/hod/laststart.h).
    if (!game_root.empty() && !TakeLastMods(game_root)) {
      rex::app::RequestShutdown(0);  // (the player's choice: the title is not launched)
      return rex::Ok();
    }
    // OpenHoD: the mod host reads the Mod Loader's inputs (src/hod/host.h).
    hod::host::OnPostSetup(OPENHOD_VERSION, title_update_);
    harmony::InstallCrashLog();
    // The in-game UI that stays (F6 settings, F2 FPS, F7 30/60, F11, notices); saved to the file the SDK loaded.
    const auto config_file = REX_PATHS().config_file.Get();
    harmony::ui::Install(GetUI(), GetGraphics(), config_file.empty() ? config_path_ : config_file);
    TellDriverFallback();
    TellSavePlace();
    harmony::InstallControllerRemap(GetInput(), settings_.remap);
    // OpenHoD: the graphics driver's finished picture as a file (the game API's picture.save, src/hod/picture.h)
    hod::picture::Install(
        [](std::function<void(hod::picture::Picture)> done) {
          rex::gpu::RequestFramePicture([done = std::move(done)](rex::gpu::FramePicture p) {
            done({p.width, p.height, std::move(p.pixels), p.is_8bpc, std::move(p.driver), std::move(p.error)});
          });
        },
        (config_file.empty() ? config_path_ : config_file).parent_path() / "pictures");
    return rex::Ok();
  }

  // Before each title is loaded, a restarted one too: the last title's online game ends and what it kept goes, while
  // no guest memory is there (online/game/game.h NewLaunch).
  rex::Result<std::shared_ptr<rex::filesystem::IFileSystemProvider>> CreateGameSource() override {
    online::game::NewLaunch();
    ReleaseFrameRate();
    return TitleApp::CreateGameSource();
  }

  // The title ended by itself (Exit Game, an error; the SDK asks "Restart" or "Exit" next): nothing tells the pads to stop
  // rumbling any more, and online's helper threads let go of the guest memory before the SDK frees it.
  void OnTitleExit(rex::kernel::TitleExitReason reason) override {
    hod::away::Disarm();
    online::game::TitleEnded();
    StopRumble();
    TitleApp::OnTitleExit(reason);
  }

  // `ui` null: before the systems run, or after a start that failed took its settings away (then the PC's language).
  static void SetTextLanguage(rex::ui::IUISystem* ui) {
    uint32_t language = 0;
    if (auto setting = rex::GetSettingsRegistry().Find("kernel.user_language")) {
      language = static_cast<uint32_t>(std::atoi((*setting)->GetText().c_str()));
    }
    if (language == 0) {
      language = static_cast<uint32_t>(ui ? rex::xam::XAMLanguage().DetectHostLanguage(*ui)
                                          : rex::xam::GetLanguageForLocales(rex::platform::GetPreferredLocales()));
    }
    hod::texts::SetLanguage(hod::textkeys::LangOfXLanguage(language));
  }

  // The box when the start fails. Without a graphics driver there is no OnInit, so this is the first text: say what the
  // player can do; the log has the SDK's own words.
  void ReportError(std::string_view message) override {
    if (rex::gpu::GetDriverFallback().none_starts) {
      REXLOG_ERROR("{}", message);
      SetTextLanguage(nullptr);
      TitleApp::ReportError(harmony::NoDriverMessage(rex::gpu::GetDriverFallback()));
      return;
    }
    TitleApp::ReportError(message);
  }

  // The log always names the driver in use; the player is told when it isn't the chosen one.
  void TellDriverFallback() {
    REXLOG_INFO("[graphics] driver in use: {}", GetGraphics().GetDriverName());
    const auto choice = rex::gpu::GetDriverFallback();
    if (const std::string text = harmony::DriverNotice(choice); !text.empty()) harmony::ui::PostNotice(text, 20.0);
  }

  // The game is loaded (title ID known), its main thread not started: patch the function table and install
  // the player's DLC packages, so the game's content scan finds them.
  rex::Result<void> OnTitleLaunch(rex::kernel::TitleRuntime& title) override {
    REX_TRY_VOID(TitleApp::OnTitleLaunch(title));
    harmony::InstallGameFixes(title);
    // OpenHoD: the mods' file overlay and hodmods\modules.txt (again at each launch: Load starts both afresh),
    // before the DLC check, which counts the host's registered modules as recompiled code.
    hod::host::OnTitleLaunch(title);
    // OpenHoD: the sprite shaders' weights read like their texels while the player's sprite filter reads by points
    // (src/hod/ports/spriteweight.h): the filter now and at each change, and the SDK's shader substitute; before the
    // shader pre-compile, which builds the substitutes' copies and their pipelines too
    sprite_filter_ = GetGraphics().GetSettings().texture_filter.Bind(
        [](const std::string& filter) { hod::spriteweight::SetFilter(filter); });
    // (not with the console-exact fetches: their reads drop the rounding offset the copies' weights count on)
    const auto exact_fetch = rex::GetSettingsRegistry().Find("gpu.xenos.exact_texture_fetch");
    // (the value the shaders are translated with, not one that waits for a full restart: the SDK's "Restart" starts
    // the title again in this process)
    if (!exact_fetch || (*exact_fetch)->GetType() != rex::SettingType::kBool ||
        !static_cast<const rex::Setting<bool>*>(*exact_fetch)->Get()) {
      hod::spriteweight::InstallShaderSubstitute();
    }
    // OpenHoD: the game's shader set (after the mods' overlay, so a replaced shader.arc counts) and the shipped seed
    // for the SDK's shader pre-compile at start (gpu.precompile_shaders; src/hod/shader_arc.h).
    if (GetGraphics().GetSettings().precompile_shaders.Get()) {
      hod::shader_arc::AddToPrecompile(title, rex::platform::GetExecutableFolder());
    }
    auto module_files = hod::host::RegisteredModuleFiles();
    // (and those of copies that run on the official modules now: a level from older tools still has its enemy's own)
    module_files.merge(hod::clones::OfficialCopyFiles());
    harmony::InstallDlcPackages(title, module_files);
    // OpenHoD: the identity registry (UUID <-> engine index) from the installed packages' declarations and
    // hodmods\identity.txt (src/hod/ids/ids_game.h); beside the HoD proxy the host is off and only official numbers are
    // known.
    if (hod::host::CurrentState() != hod::host::State::kOffProxy) {
      // (the registry's conflicts as overlay notices, T-recomp-fork-uuid-conflict-notice; 30 s, so one posted here
      // is still up at the title after a long boot or the shader pre-compile)
      hod::ids::SetNoticeSink([](const std::string& text) { harmony::ui::PostNotice(text, 30.0); });
      hod::ids::Arm(rex::platform::GetExecutableFolder(), harmony::DlcContentFolder(), title_update_);
      // the Mod Loader's music choices for chapters above 32 (src/hod/ports/chapter_music.h)
      hod::chaptermusic::Read(harmony::DlcContentFolder());
    }
    // OpenHoD: this launch has new guest memory and has read no save (the SDK's "Restart" starts the title again in this
    // process): what the characters and items kept from the last one is forgotten, before anything below can ask.
    hod::savefile::NewLaunch();
    hod::savefile::Arm(title.GetFileSystem(), [](const std::string& text) { harmony::ui::PostNotice(text, 20.0); });
    hod::chars::build::NewLaunch();
    hod::items::save::NewLaunch(hod::items::replay::kModel);
    hod::items::replay::Reset();
    hod::bestiary::Reset();
    // the guest addresses the ported heaps, lists and draw code keep, and a stage that was never left
    hod::guestroom::NewLaunch();
    hod::formtitle::NewLaunch();
    hod::objheap::NewLaunch();
    hod::soundheap::NewLaunch();
    hod::soundcues::NewLaunch();
    hod::soundlists::NewLaunch();
    hod::scratch::NewLaunch();
    hod::listchain::NewLaunch();
    hod::drawlayers::NewLaunch();
    hod::offscreen::NewLaunch();
    // at the frame rate 60 the fixed-step ports take the original game's step, at any other rate the scaled one
    // (src/hod/ports/framestep.h): the setting now and at each change, the online lock at 60 too
    original_step_ = rex::Bind<rex::f64, bool>(
        [title_rate = GetUI().GetSettings().video_mode_refresh_rate.Get()](const rex::f64& rate, const bool& vsync) {
          const bool original = hod::framestep::IsOriginalRate(rate, vsync, title_rate);
          hod::framestep::SetOriginalStep(original);
          REXLOG_INFO("openhod: enemy steps: {} (frame rate setting {:g})",
                      original ? "the original game's" : "scaled by the frame time", rate);
        },
        GetGraphics().GetSettings().vblank_rate, GetGraphics().GetSettings().vsync);
    quiet_waits_ = settings_.harmony.quiet_waits.Bind([](const bool& on) { hod::quietwait::SetOption(on); });
    // the player's "Skip far sprites" (Graphics page), now and at each change
    far_sprites_ = settings_.harmony.skip_far_sprites.Bind([](const bool& on) { hod::offscreen::SetOption(on); });
    // the player's "Character voices", now and at each change
    voices_ = settings_.harmony.character_voices.Bind([](const std::string& who) { hod::voices::SetChoice(who); });
    hod::stagekind::NewLaunch();
    hod::clones::NewLaunch();
    hod::bosscopy::NewLaunch();
    online::game::countsync::NewLaunch();
    online::game::netlib::NewLaunch();
    // OpenHoD: the behaviour engine and the collision kinds (host.h), once the packages' declarations are known: a mod
    // loading here may ask them (hod.mod_characters, the voice-language mod). Off beside the HoD proxy and without
    // inputs (it returns at once then).
    hod::host::OnTitleLaunchEngines(title);
    if (hod::host::CurrentState() != hod::host::State::kOffProxy) {
      // the Compendium's seen flag (src/hod/bestiary_seen.h) and the option that lists seen entries
      hod::bestiary::SetShowSeenSource([] {
        const auto* s = harmony::Settings();
        return s != nullptr && s->harmony.compendium_seen.Get();
      });
      hod::bestiary_seen::Arm(title_update_);
      // enemies spawned at run time (src/hod/spawn/spawn.h): the drain in the stage update, the host's SPN online
      hod::spawn::Arm(title_update_);
      // what a level's script changes in its stage: doors, levers, lifts, blocks (src/hod/stageorder/stageorder.h)
      hod::stageorder::Arm(title_update_);
      // Quit Stage in the START menu (src/hod/quitstage/quitstage.h): online, the host's word to the guests
      hod::quitstage::Arm(title_update_);
      // enemies held and thrown by a player (src/hod/grab/grab.h)
      hod::grab::Arm(title_update_);
      // the sound feed (src/hod/sound/feed.h): empty sound queues in the log
      hod::sound::Arm(&GetAudio(), title_update_);
      // every installed character is in the game's table, mod characters by UUID (src/hod/chars/chars.h)
      hod::chars::Arm(title_update_);
      // looks: the entries mods add to a character's color picker (src/hod/chars/looks.h)
      hod::chars::looks::Arm(title_update_);
      // Character Select lists the characters by UUID (src/hod/chars/select.h): names, art and the Mod Loader's order
      if (title_update_)
        hod::chars::select::Arm(rex::platform::GetExecutableFolder(), harmony::DlcContentFolder(),
                                [](const std::string& text) { harmony::ui::PostNotice(text, 8.0); });
      // the voice a mod character has on Character Select (src/hod/chars/selvoice.h)
      hod::chars::selvoice::Arm(title_update_);
      // skill sets: a character's pages of skill slots, switched with skill + "Next skill set" (src/hod/chars/sets.h)
      hod::chars::sets::Arm(title_update_);
      // extra slot groups: a mod character's extra slots sharing a stock slot's menu row (src/hod/chars/groups.h)
      hod::chars::groups::Arm(title_update_);
      // replays by UUID: a replay names its mod content by UUID and plays with this run's numbers
      // (src/hod/play/replay_ids_game.h)
      hod::replayids::Arm(title_update_, [](const std::string& text) { harmony::ui::PostNotice(text, 12.0); });
    }
    online::game::chain::SetScreen([](const std::string& text) { harmony::ui::PostNotice(text, 12.0); });
    online::game::chsync::SetScreen([](const std::string& text) { harmony::ui::PostNotice(text, 15.0); });
    hod::play::SetNextChapterHint(&hod::nextchapter::WriteHint);
    hod::play::SetNextChapterMissing(
        [] { harmony::ui::PostNotice(hod::texts::Say(hod::texts::Msg::kNextChapterMissing), 12.0); });
    hod::host::OnPostLaunchModule();
    // The in-game Graphics page (Settings' sixth row -> book page 64; OPENHOD_GRAPHICS_MENU.md §6).
    hod::gfxpage::Install(title);
    hod::onlinepage::Install(title);
    // Script enemies (src/hod/scriptenemy/brain.h): the functions their objects answer the game with
    hod::scriptenemy::SetLog([](const std::string& line) { REXLOG_WARN("openhod: {}", line); });
    hod::scriptenemy::Install([&title](PPCFunc* f) -> uint32_t {
      const auto at = title.AllocateThunk(f);
      return at ? *at : 0;
    });
    // ... and those of the copies of DLC enemies that run on the official modules (dlccopy.h)
    hod::scriptenemy::dlccopy::SetLog([](const std::string& line) { REXLOG_WARN("openhod: {}", line); });
    hod::scriptenemy::dlccopy::Install([&title](PPCFunc* f) -> uint32_t {
      const auto at = title.AllocateThunk(f);
      return at ? *at : 0;
    });
    // F7: online for this start (--hod.online etc., or the HOD_* test variables; off = the SDK's own XAM/XNet/socket
    // calls). Online plays at 60 FPS for this start: the lock layer is never saved, so the player's limit returns.
    online::game::StartupInfo info;
    info.build = title_update_ ? "2.04" : "1.04";
    info.dlc = harmony::EnabledOfficialDlc();
    info.fork_version = OPENHOD_VERSION;
    info.title_update = title_update_;
    info.data_dir = config_path_.parent_path();
    const auto& hod = settings_.online;
    info.args = {hod.online.Get(), hod.join.Get(), hod.port.Get(), hod.upnp.Get(),
                 hod.name.Get(), hod.ipjoin.Get(), hod.lobby.Get(), hod.listen.Get(), hod.roomserver.Get()};
    // The game's frame rate is the guest vblank rate (gpu.vblank_rate, with vsync on or off); gpu.frame_limit only
    // drops presents, so the game would still step at the player's rate under it.
    info.saved = ReadSavedOnline();
    info.force_60fps = [this] {
      rate_before_online_ = GetGraphics().GetSettings().vblank_rate.GetEntry();
      if (auto set = GetGraphics().GetSettings().vblank_rate.Set(rex::SettingLayer::kLock, 60.0); !set) {
        REXLOG_WARN("[online] could not hold the frame rate at 60: {}", set.error().GetDescription());
        rate_before_online_.reset();
      }
    };
    // (30 s, as the registry's conflicts: one posted here is still up at the title after a long boot)
    info.screen = [](const std::string& text) { harmony::ui::PostNotice(text, 30.0); };
    online::game::Startup(info);
    // OpenHoD: Discord Rich Presence and Join (src/online/game/discord_game.h). A test's start (as ReadSavedOnline's) shows
    // nothing in the Discord of the person at the PC and writes nothing into the registry, unless it names an id.
    {
      online::game::discord_game::Config dc;
      dc.enabled = settings_.harmony.discord_presence.Get();
      dc.name_mods = settings_.harmony.discord_mods.Get();
      const std::string id = settings_.harmony.discord_app_id.Get();
      const bool test = !hod::ProcessEnv("HOD_SOFT_PAD").empty() || hod::api::TestStart() || hod::TestKeysWanted();
      // (nor does a start into a chapter, the Level Editor's Play: HoD Tools puts the saves from before it back at its end, those of
      // an online game a Join would have led to as well)
      if (test ? !id.empty() : settings_.play.chapter.Get().empty()) dc.app_id = online::discord::AppIdOf(id);
      dc.own_command = hod::host::WindowTitleSuffix().empty();
      dc.folders = last_mods_folders_;
      dc.notice = [](const std::string& text) { harmony::ui::PostNotice(text, 10.0); };
      online::game::discord_game::Start(dc);
    }
    // OpenHoD direct play (src/hod/play/play_game.h): the game's boot and menus have a direct-play entry; a launch
    // request (--play.chapter ...) boots straight into that chapter. Single player only: refused with an online start.
    {
      const auto& play = settings_.play;
      // --play.save=scratch: saved games for this start under a seeded scratch root (src/hod/play/scratch.h), before
      // the game opens any save. A scratch start that can't be made stops here (never the player's save instead).
      REX_TRY_VOID(ArmScratchSave(title, play.save.Get(), online::game::StartRequested()));
      const hod::play::LaunchArgs launch{play.chapter.Get(), play.character.Get(), play.difficulty.Get()};
      // (only this process's first start plays the launch request: "Restart" after Exit Game goes to the title)
      hod::play::Arm(title_update_, online::game::StartRequested(), launch, std::exchange(play_armed_, true));
      // Game-sense kits only (never a --play.* setting): player 1's sign-in seen N title frames late.
      if (const std::string late = hod::ProcessEnv("HOD_TEST_SIGNIN_FRAMES"); !late.empty()) {
        const int frames = std::clamp(std::atoi(late.c_str()), 0, 600);
        hod::play::SetTestSignInDelay(static_cast<uint32_t>(frames));
        REXLOG_INFO("[hod] test: player 1's sign-in counts {} title frame(s) late", frames);
      }
    }
    // OpenHoD game API: the tools' pipe (src/hod/api/api_game.h), now that this start's online mode is known (a test
    // token and an online start are refused together; commands in a group follow F7's host / owner authority).
    hod::api::StartPipe(online::game::StartRequested(), &online::game::ApiInGroup, &online::game::ApiIsHost);
    // OpenHoD on a phone: the player looks at another app (src/hod/away/away.h): the game stands still, online it goes on.
    hod::away::Arm(title_update_, title, GetAudio(), GetInput(), &online::game::StillOnline);
    // The ITEM button of a phone's touch controls (src/hod/touchpad/item.h); on a PC only for the kits' test key.
#if defined(__ANDROID__)
    if (title_update_) hod::touchpad::Arm();
#else
    if (title_update_ && hod::TestKeysWanted()) hod::touchpad::Arm();
#endif
    return rex::Ok();
  }

  // --play.save (src/hod/play/scratch.h): "scratch" points the content manager's saved games at a copy of the
  // player's save for this start, and the achievement manager at a copy of its unlock file. Fails closed: a value it
  // doesn't know, an online start, or a copy that fails stops the start with an error box (the caller asked for the
  // player's save to stay untouched; playing on it instead would break that). Again at each title launch (an SDK
  // title restart makes new managers): the mode is set afresh each time.
  rex::Result<void> ArmScratchSave(rex::kernel::TitleRuntime& title, const std::string& value, bool online) {
    using namespace hod::play::scratch;
    SetStartMode(Mode::kReal);
    if (scratch_armed_) {
      Remove(scratch_paths_);
      scratch_armed_ = false;
    }
    Mode mode = Mode::kReal;
    std::string why;
    if (!ParseMode(value, &mode, &why)) return RefuseScratch("--play.save: " + why);
    if (mode != Mode::kScratch) return rex::Ok();
    if (online) return RefuseScratch("--play.save=scratch: this start is online (direct play is single player)");
    std::error_code ec;
    const auto user_root = std::filesystem::absolute(REX_PATHS().user_root.Get(), ec);
    if (ec || REX_PATHS().user_root.Get().empty()) return RefuseScratch("--play.save=scratch: no user data folder");
    const Paths paths = PlanPaths(user_root, ThisProcessId());
    bool seeded = false;
    if (const std::string bad = Seed(paths, &seeded); !bad.empty())
      return RefuseScratch("--play.save=scratch: the scratch save could not be made: " + bad);
    title.GetContentManager().SetSavedGameRoot(paths.root);
    title.GetAchievementManager().LoadUnlockStateFrom(paths.root, 0x58410A7A);
    hod::behaviour::StoresOffForScratch();  // (the mods' save data lives beside the player's real save)
    scratch_paths_ = paths;
    scratch_armed_ = true;
    SetStartMode(Mode::kScratch);
    REXLOG_INFO("openhod: play: scratch save at {} ({}); the player's save is not written",
                PathText(paths.root), seeded ? "a copy of the player's save" : "no save to copy: the title asks to make one");
    return rex::Ok();
  }

  rex::Result<void> RefuseScratch(const std::string& why) {
    REXLOG_ERROR("openhod: play: {}: the game does not start (the player's save is left untouched)", why);
    GetUI().ShowMessage(rex::MessageType::kError, hod::texts::Say(hod::texts::Msg::kScratchTitle),
                        hod::texts::Say(hod::texts::Msg::kScratch, {why}));
    return rex::Err(rex::ErrorCategory::kConfig, why);
  }

  // OpenHoD: the app stops: online's helper threads let go of the guest memory before the SDK frees it.
  void OnStop() override {
    hod::away::Disarm();
    online::game::TitleEnded();
    TitleApp::OnStop();
  }

  // Shutdown: the guest is stopped (TitleApp::OnStop ran first); logging still works.
  void OnShutdown() override {
    StopRumble();
    online::game::discord_game::Stop();
    online::game::Shutdown();
    if (scratch_armed_) hod::play::scratch::Remove(scratch_paths_);
    harmony::RemoveControllerRemap();
    harmony::ui::Uninstall();
    hod::gfxpage::Shutdown();     // (an unanswered display change is not saved)
    hod::onlinepage::Shutdown();
    harmony::ui::SaveSettings();  // F11, F6 and console changes (OPENHOD_LAUNCHER_SPEC.md §3.4)
    hod::host::OnShutdown();
    TitleApp::OnShutdown();
  }

 private:
  // The online.* settings for this launch. A test (Game-sense hands it its software pads or a test token) and a direct play
  // never go online by them; on Android the app's own Online page starts online, with the notice that keeps the game going.
  online::game::SavedOnline ReadSavedOnline() {
    const auto& s = settings_.saved_online;
    online::game::SavedOnline out;
    out.play = s.play.Get();
    out.who = s.who.Get();
    out.name_from = s.name_from.Get();
    out.name = s.name.Get();
    out.port = std::to_string(s.port.Get());
    out.steam_direct = s.steam_direct.Get();
    out.direct_too = s.direct_too.Get();
    out.code_discord = settings_.harmony.discord_codes.Get();
    out.router = s.router.Get();
#if !defined(__ANDROID__)
    out.plain_start = settings_.play.chapter.Get().empty() && settings_.play.save.Get().empty() &&
                      hod::ProcessEnv("HOD_SOFT_PAD").empty() && !hod::api::TestStart();
#endif
    return out;
  }

  // False: the player chose to close the game.
  bool TakeLastMods(const std::filesystem::path& game_root) {
    const auto& play = settings_.play;
    hod::laststart::Start start;
    start.save_root = REX_PATHS().user_root.Get();
    start.game_root = game_root;
    start.without = settings_.online.mods.Get() == "off";
    start.direct_play = !play.chapter.Get().empty() || !play.save.Get().empty();
    start.test = !hod::ProcessEnv("HOD_SOFT_PAD").empty() || hod::api::TestStart();
    return hod::laststart::Take(
        start,
        [this](const std::string& title, const std::string& body, const std::vector<std::string>& buttons) {
          rex::ui::ChoiceConfig box;
          box.type = rex::MessageType::kWarning;
          box.title = title;
          box.body = body;
          box.buttons = buttons;
          const auto chosen = GetUI().ShowChoice(box);
          return chosen ? static_cast<int>(*chosen) : -1;
        },
        [](const std::string& text) { harmony::ui::PostNotice(text, 6.0); },
        [this](const std::filesystem::path& game, const std::filesystem::path& update) {  // (as its command line would)
          auto& paths = GetTitleRuntime().GetTitlePaths();
          last_mods_folders_ = {{L"title.game_root", game.wstring()}, {L"title.update_root", update.wstring()}};
          for (auto [setting, folder] : {std::pair{&paths.game_root, &game}, std::pair{&paths.update_root, &update}}) {
            if (folder->empty()) continue;
            if (auto set = setting->Set(rex::SettingLayer::kCommandLine, *folder); !set) {
              REXLOG_WARN("[last start] {} could not be set: {}", PathText(*folder), set.error().GetDescription());
            }
          }
        });
  }

  // The last title's online game is over (a restart in this process): the player's frame rate returns.
  void ReleaseFrameRate() {
    if (!rate_before_online_) return;
    const rex::SettingEntry before = *std::exchange(rate_before_online_, std::nullopt);
    if (auto put = GetGraphics().GetSettings().vblank_rate.Unlock(before.layer, before.text); !put) {
      REXLOG_WARN("[online] the frame rate stays held at 60: {}", put.error().GetDescription());
    }
  }

  // The motors keep the last speed they were given until somebody gives another one.
  void StopRumble() {
    for (rex::u32 user = 0; user < rex::hid::IInputSystem::kMaxUsers; ++user) {
      [[maybe_unused]] const auto stopped = GetInput().SetVibration(user, {});
    }
  }

  static std::string PathText(const std::filesystem::path& path) {
    const auto text = path.u8string();
    return std::string(text.begin(), text.end());
  }

  // The settings file the SDK reads (app.config_file, OpenHoD.toml next to the exe unless set). One under the old name is taken
  // over first (names.h). A v0.8 file is converted in place, its original kept beside it (.v08.bak). When the SDK reads the
  // settings from another folder than the exe's and has no file there yet, the file next to the exe is
  // converted into it. A config_file given on the command line applies only after this step: that file is not
  // converted.
  rex::Result<void> MigrateConfig(rex::SettingsRegistry& settings) {
    namespace names = harmony::names;
    const auto exe_dir = rex::platform::GetExecutableFolder();
    auto target = REX_PATHS().config_file.Get();
    if (target.empty()) target = exe_dir / names::kSettings;
    std::error_code ec;
    if (target.filename() == names::kSettings) {
      // (beside it; where the SDK keeps the settings of a program it can't write beside; beside the program)
      for (const auto& folder : {target.parent_path(), rex::platform::GetUserConfigFolder(names::kOldApp), exe_dir}) {
        if (folder.empty() || (folder == exe_dir && std::filesystem::exists(exe_dir / names::kSettings, ec))) continue;
        bool failed = false;
        if (auto said = names::TakeSettings(folder, target, &failed); !said.empty()) migration_notes_.push_back(std::move(said));
        if (failed) {  // (the old file is read and written until a later start can take it over)
          target = folder / names::kOldSettings;
          REX_TRY_VOID(settings.SetText(rex::SettingLayer::kTitle, "app.config_file", PathText(target)));
          break;
        }
      }
    }
    config_path_ = target;
    const auto legacy = exe_dir / names::kSettings;
    const bool same = std::filesystem::equivalent(target, legacy, ec);
    const auto source = (same || std::filesystem::exists(target, ec)) ? target : legacy;
    auto result = harmony::config::MigrateFile(source, target);
    using harmony::config::FileStatus;
    switch (result.status) {
      case FileStatus::kMigrated:
        config_migrated_ = true;
        migration_notes_.push_back("moved " + PathText(target.filename()) + " to the v0.14 setting names" +
                                   (result.backup.empty() ? std::string()
                                                          : ", original kept as " + PathText(result.backup.filename())));
        break;
      case FileStatus::kCopied:
        migration_notes_.push_back("copied " + PathText(source) + " to " + PathText(target));
        break;
      case FileStatus::kParseError:
        config_unreadable_ = true;
        migration_error_ = PathText(source) + ": " + result.message;
        break;
      case FileStatus::kWriteError:
        migration_error_ = PathText(source) + " was not converted to the v0.14 setting names: " + result.message;
        break;
      case FileStatus::kNoFile:
      case FileStatus::kUpToDate:
        break;
    }
    for (auto& note : result.notes) migration_notes_.push_back(std::move(note));
    return rex::Ok();
  }

  // Where saves and the shader cache go: harmony.save_location and harmony.cache_location from the settings
  // file, read here because the file applies only after OnConfigure. Set at the title layer, so [app] user_root
  // / cache_root in the file and --user_data_root on the command line still win.
  //   save_location:  install (default) = <exe folder>\user; documents = <Documents>\OpenHoD Saves on Windows, the XDG
  //                   data home + "/OpenHoD Saves" elsewhere (up to 2026-12 "harmonyrecomp" there, copied over once: names.h; the
  //                   layout under the folder is <XUID>/<TitleID>/<type>/<name>); anything else = that
  //                   folder. Not named in the file, or not writable beside the game: save_place.h.
  //   cache_location: saves (default) = <save folder>\cache (the SDK's {app.user_root}/cache);
  //                   documents = <Documents>\OpenHoD Saves\cache; install = <exe folder>\cache; or a folder.
  // Changing a location does not move what is already in the old one.
  void ApplyStorageLocations(rex::SettingsRegistry& settings) {
    using namespace harmony::saveplace;
    Ask ask;
    std::string cache = "saves";
    bool by_path = false;  // the file names the save folder itself: nothing is taken over, it would name the old one still at the next start
    std::error_code ec;
    if (!config_path_.empty() && std::filesystem::exists(config_path_, ec)) {
      try {
        const auto table = toml::parse_file(PathText(config_path_));  // UTF-8: toml++ widens it
        ask.named = table["harmony"]["save_location"].value_or(ask.named);
        cache = table["harmony"]["cache_location"].value_or(cache);
        by_path = !table["app"]["user_root"].value_or(std::string()).empty();
      } catch (const toml::parse_error&) {
        // The SDK reports the broken file; the defaults apply.
      }
    }
    ask.exe_dir = rex::platform::GetExecutableFolder();
    const auto documents = rex::platform::GetUserFolder();
    if (!documents.empty()) ask.documents = harmony::names::SaveFolderIn(documents);
    // (the log is not open yet: its folder is there from an earlier start)
    ask.ran_before = config_migrated_ || std::filesystem::exists(ask.exe_dir / "logs", ec) ||
                     std::filesystem::exists(harmony::config::BackupPathFor(ask.exe_dir / harmony::names::kOldSettings), ec) ||
                     std::filesystem::exists(harmony::config::BackupPathFor(ask.exe_dir / harmony::names::kSettings), ec);
    const auto refuse = [this](const std::string& value) {
      migration_error_ = "save or cache location \"" + value +
                         "\" is neither a full path nor relative to the game folder: using the default";
    };
    auto set = [&](const char* name, const std::filesystem::path& path) {
      if (path.empty()) return;
      if (auto r = settings.SetText(rex::SettingLayer::kTitle, name, PathText(path)); !r) {
        migration_error_ = std::string(name) + ": " + r.error().GetDescription();
      }
    };
    save_place_ = Choose(ask);
    by_path = by_path || (save_place_.why == Why::kNamed && !IsWord(ask.named));
    if (!by_path && !documents.empty() && ask.documents != documents / harmony::names::kSaves && save_place_.root == ask.documents) {
      std::string error;
      save_place_.root = harmony::names::TakeSaves(documents, &error);
      migration_notes_.push_back(error.empty() ? "saves taken over from " + PathText(ask.documents)
                                               : PathText(ask.documents) + " could not be copied to the new name (" + error +
                                                     "): used as it is");
      ask.documents = save_place_.root;
    }
    documents_saves_ = ask.documents;
    if (save_place_.refused) refuse(ask.named);
    set("app.user_root", save_place_.root);
    if (!cache.empty() && cache != "saves") {
      // A refused folder leaves the cache at its default (<save folder>\cache).
      const auto cache_root = Resolve(cache, ask.exe_dir, ask.documents.empty() ? ask.documents : ask.documents / "cache",
                                      ask.exe_dir / "cache");
      if (cache_root.empty()) refuse(cache);
      set("app.cache_root", cache_root);
    }
    std::string note = "saves: " + PathText(save_place_.root);
    switch (save_place_.why) {
      case Why::kNamed: note += " (harmony.save_location = " + ask.named + ")"; break;
      case Why::kBeside: note += " (the default)"; break;
      case Why::kKept:
        note += " (this copy's saves are there already; copied into " + PathText(ask.exe_dir / "user") + " they are used from there)";
        break;
      case Why::kNotWritable: note += " (nothing can be written in " + PathText(save_place_.wanted) + ")"; break;
    }
    migration_notes_.push_back(note + ", cache: " + cache);
  }

  // Tells the player when saves go to Documents because nothing can be written beside the game, in full the first time and in
  // a line after that; and, when it can be written there again, where the saves from then are. Not when something above the
  // settings file (the command line, [app] user_root) chose the folder.
  void TellSavePlace() {
    using namespace harmony::saveplace;
    using hod::texts::Msg;
    using hod::texts::Say;
    if (REX_PATHS().user_root.Get() != save_place_.root) return;
    if (save_place_.why != Why::kNotWritable) {
      if (documents_saves_.empty() || save_place_.root == documents_saves_ ||
          !NoteIsOver(documents_saves_, rex::platform::GetExecutableFolder() / "user")) {
        return;
      }
      DropNote(documents_saves_);
      GetUI().ShowMessage(rex::MessageType::kInfo, Say(Msg::kSavesElsewhereTitle),
                          Say(Msg::kSavesBack, {PathText(save_place_.root), PathText(documents_saves_)}));
      return;
    }
    REXLOG_WARN("[config] nothing can be written in {}: saves are in {}", PathText(save_place_.wanted),
                PathText(save_place_.root));
    if (HasNote(save_place_.root)) {
      harmony::ui::PostNotice(Say(Msg::kSavesElsewhereNotice, {PathText(save_place_.root)}), 8.0);
      return;
    }
    PutNote(save_place_.root, save_place_.wanted);
    GetUI().ShowMessage(rex::MessageType::kWarning, Say(Msg::kSavesElsewhereTitle),
                        Say(Msg::kSavesElsewhere, {PathText(save_place_.wanted), PathText(save_place_.root)}));
  }

  // A game_root that cannot be the game: a missing path, or a folder without default.xex. A package or disc
  // image file (game_root may name one) is left alone.
  static bool IsStaleGameFolder(const std::filesystem::path& root) {
    std::error_code ec;
    if (!std::filesystem::exists(root, ec)) return true;
    return std::filesystem::is_directory(root, ec) && !std::filesystem::exists(root / "default.xex", ec);
  }

  // The game data without title.game_root: assets/ next to the exe (an installed game), or the project's
  // assets/ for a build in out/build/<preset>/.
  static std::filesystem::path FindGameRoot() {
    const auto exe_dir = rex::platform::GetExecutableFolder();
    for (const auto& dir : {exe_dir / "assets", exe_dir / ".." / ".." / ".." / "assets"}) {
      std::error_code ec;
      if (std::filesystem::exists(dir / "default.xex", ec)) {
        auto canonical = std::filesystem::weakly_canonical(dir, ec);
        return ec ? dir : canonical;
      }
    }
    return {};
  }

  harmony::AppSettings settings_;
  rex::ScopeGuard original_step_;  // (a watch on the graphics system's settings: the base class's, gone after it)
  rex::ScopeGuard far_sprites_;  // (after settings_: gone first)
  rex::ScopeGuard voices_;  // (as far_sprites_)
  rex::ScopeGuard quiet_waits_;
  rex::ScopeGuard sprite_filter_;  // (as original_step_)
  std::filesystem::path config_path_;
  std::vector<std::string> migration_notes_;
  std::string migration_error_;
  bool config_migrated_ = false;    // this start converted a v0.8 settings file
  harmony::saveplace::Place save_place_;
  std::filesystem::path documents_saves_;  // the save folder "documents" stands for
  bool config_unreadable_ = false;  // the settings file is no valid TOML: the player is told
  bool title_update_ = false;
  std::optional<rex::SettingEntry> rate_before_online_;  // the player's frame rate while online holds it at 60
  // --play.save=scratch for this start (ArmScratchSave): its root, removed at shutdown
  hod::play::scratch::Paths scratch_paths_;
  bool scratch_armed_ = false;
  std::vector<std::pair<std::wstring, std::wstring>> last_mods_folders_;  // (TakeLastMods; for Discord's Join)
  bool play_armed_ = false;  // direct play was armed by an earlier title start of this process
};
