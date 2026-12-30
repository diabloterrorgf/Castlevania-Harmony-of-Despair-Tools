// OpenHoD: the mod host (host.h).
#include "host.h"

#include <atomic>
#include <cstdio>
#include <exception>
#include <mutex>
#include <optional>
#include <span>
#include <string_view>
#include <system_error>
#include <vector>

#include <rex/filesystem/file_system.h>
#include <rex/kernel/guest_memory.h>
#include <rex/kernel/memory_view.h>
#include <rex/kernel/module.h>
#include <rex/kernel/title_paths.h>
#include <rex/kernel/title_runtime.h>
#include <rex/logging/log_category.h>
#include <rex/ppc/context.h>
#include <rex/platform/file.h>
#include <rex/platform/lock_order.h>
#include <rex/result.h>
#include <rex/setting.h>
#include <rex/settings_registry.h>

#include "api/api.h"
#include "api/api_ext.h"
#include "api/api_game.h"
#include "api/model/model_game.h"
#include "bosscopy.h"
#include "bus.h"
#include "chars/modules.h"
#include "behaviour/bh_host.h"
#include "clones_game.h"
#include "enemyrec.h"
#include "collision.h"
#include "files.h"
#include "files_vfs.h"
#include "grab/grab_game.h"
#include "ids/registry.h"
#include "chars/groups.h"
#include "chars/sets.h"
#include "items/items_decl.h"
#include "bossroom/bossroom.h"
#include "levelevents/levelevents.h"
#include "items/glyphw.h"
#include "items/shotcopies.h"
#include "items/wcat.h"
#include "../online/game/countsync_game.h"
#include "../online/game/game.h"
#include "levelrules/levelrules.h"
#include "levelrules/stagekind.h"
#include "nextchapter/nextchapter.h"
#include "nextchapter/nextchapter_game.h"
#include "skeletons/skeletons.h"
#include "ports/guestroom.h"
#include "ports/listchain.h"
#include "ports/texpool.h"
#include "ports/offscreen.h"
#include "platform/librarybuild.h"
#include "ports/objheap.h"
#include "modules.h"
#include "musiczones.h"
#include "options.h"
#include "slots.h"
#include "survivalarena.h"
#include "spawn/spawn_game.h"
#include "standin.h"
#include "textkeys.h"
#include "chars/palette_game.h"
#include "tilemap_game.h"

#ifdef _WIN32
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#endif

// The game's own recompiled modules (generated/<preset>/module_registry.cpp, written by the codegen).
void RegisterRecompiledModules(rex::kernel::IModuleRegistry& modules);

namespace hod::host {

namespace {

State g_state = State::kStock;
Inputs g_inputs;
CopyOptions g_options;
rex::SettingsRegistry* g_settings = nullptr;  // the app's (lives as long as the app)
bool g_title_update = true;            // OnPostSetup: a title update 2 build (the API model's facts hold for it)
std::string g_version;                  // OnPostSetup: the OpenHoD version (the game API's game.version)
bool g_early_proxy = false;             // the HoD proxy was next to the exe at OnConfigure: early options left out
std::mutex g_early_mu;                  // (EarlyLine may be called from any thread)
std::vector<std::string> g_early_log;   // lines from before logging was up (under g_early_mu)
std::atomic<bool> g_log_up{false};      // OnPostSetup printed the early lines: later ones go straight to the log
std::atomic<int> g_game_port{-1};
std::set<std::string> g_module_files;  // RegisteredModuleFiles (written and read on the UI thread at launch)

std::string U8(const std::filesystem::path& p) {
  const auto s = p.u8string();
  return std::string(s.begin(), s.end());
}

void BusLog(const char* line) { REXLOG_WARN("{}", line); }

// A line for the log; before logging is up it is kept for OnPostSetup.
void EarlyLine(std::string line) {
  std::lock_guard<std::mutex> lock(g_early_mu);
  if (g_log_up.load(std::memory_order_acquire)) {
    REXLOG_INFO("openhod: {}", line);
    return;
  }
  g_early_log.push_back(std::move(line));
}

// Prints the lines kept from before logging was up; from then on EarlyLine logs at once.
void FlushEarlyLog() {
  std::lock_guard<std::mutex> lock(g_early_mu);
  for (const auto& line : g_early_log) REXLOG_INFO("openhod: {}", line);
  g_early_log.clear();
  g_early_log.shrink_to_fit();
  g_log_up.store(true, std::memory_order_release);
}

// ---- files and modules ----

void MountFiles(rex::kernel::TitleRuntime& title) {
  files::SetGameFiles(title.GetTitlePaths().game_root.Get(), nullptr);  // (Mount gives it the mods' files too)
  std::string table;
  for (const auto& [name, value] : g_inputs.vars) {
    if (name == "HOD_REDIRECTS") table = value;
  }
  if (table.empty()) return;
  if (table.size() > 32767) {
    REXLOG_WARN("openhod: redirects: off (HOD_REDIRECTS is too long)");
    return;
  }
  auto& paths = title.GetTitlePaths();
  const std::filesystem::path game_root = paths.game_root.Get(), update_root = paths.update_root.Get();
  const files::Table t = files::ReadTable(std::filesystem::path(std::u8string(table.begin(), table.end())), game_root);
  if (!t.on) {
    REXLOG_WARN("openhod: redirects: off ({})", t.off_reason);
    return;
  }
  std::vector<std::string> log;
  files::Mount(&title.GetFileSystem(), game_root, update_root, t, &log,
               [](const std::string& line) { REXLOG_INFO("openhod: {}", line); });
  for (const auto& line : log) REXLOG_INFO("openhod: {}", line);
  // With title.game_writable (the player's own choice) the game folder takes writes, and a write to a file the
  // overlay serves copies the mod's file into the game folder (the file system's copy-on-write). HoD writes no
  // game file, but say it.
  if (g_settings) {
    if (auto w = g_settings->Find("title.game_writable"); w && *w && (*w)->GetText() == "true") {
      REXLOG_WARN("openhod: redirects: title.game_writable is on: a game write to a mod's file would copy it into the "
                  "game folder");
    }
  }
}

// Records the guest paths the game registers itself (the generated list), without touching the runtime's registry.
class PathRecorder final : public rex::kernel::IModuleRegistry {
 public:
  std::vector<std::string> paths;

  std::optional<rex::kernel::X_HANDLE> GetModule(std::string_view, bool) override { return std::nullopt; }
  std::optional<rex::kernel::X_HANDLE> GetExecutable() const override { return std::nullopt; }
  std::optional<rex::kernel::X_HANDLE> FindKernelModule(std::string_view) override { return std::nullopt; }
  std::optional<rex::kernel::X_HANDLE> FindUserModule(std::string_view) override { return std::nullopt; }
  bool IsKernelModule(std::string_view) override { return false; }
  std::vector<rex::kernel::X_HANDLE> GetKernelModules() override { return {}; }
  std::vector<rex::kernel::X_HANDLE> GetUserModules() override { return {}; }
  rex::Result<rex::kernel::X_HANDLE> LoadUserModule(std::string_view, bool) override { return Refused(); }
  void UnloadUserModule(rex::kernel::X_HANDLE, bool) override {}
  void AddImportCandidate(std::string_view) override {}
  rex::Result<rex::kernel::X_HANDLE> RegisterKernelModule(rex::kernel::X_HANDLE) override { return Refused(); }
  void RegisterRecompiledModule(const char*, const char* guest_path, const char*) override {
    if (guest_path) paths.emplace_back(guest_path);
  }
  rex::platform::RankedMutex& GetLoadCountMutex() override { return mutex_; }

 private:
  static rex::Result<rex::kernel::X_HANDLE> Refused() {
    return rex::Err<rex::kernel::X_HANDLE>(rex::ErrorCategory::kRuntime, "a list of paths only");
  }
  rex::platform::RankedMutex mutex_{rex::platform::LockRank::kLeaf};
};

// Guest paths compared as the runtime does: slashes either way, letter case ignored.
bool SameGuestPath(std::string a, std::string b) {
  for (auto* s : {&a, &b}) {
    for (char& c : *s) {
      if (c == '\\') c = '/';
      if (c >= 'A' && c <= 'Z') c = static_cast<char>(c + 32);
    }
  }
  return a == b;
}

void RegisterModules(const std::filesystem::path& exe_dir, rex::kernel::TitleRuntime& title) {
  const auto build = platform::LoadedLibraryBuild(kRuntimeLibrary);
  PathRecorder own;
  RegisterRecompiledModules(own);
  const auto list = modules::Read(
      exe_dir, {kRuntimeLibrary, build.time_stamp, build.image_size, build.id},
      [&own](const std::string& guest) {
        for (const auto& p : own.paths) {
          if (SameGuestPath(p, guest)) return true;
        }
        return false;
      },
      [](const std::filesystem::path& p) {
        std::error_code ec;
        return std::filesystem::is_regular_file(p, ec);
      });
  for (const auto& line : list.log) REXLOG_INFO("openhod: {}", line);
  auto& registry = title.GetModuleRegistry();
  slots::Reset();  // (a new launch: the slots are claimed again from this list)
  chars::modules::GlobalHost().Reset();
  int fixed = 0, any = 0, player_fixed = 0, player_any = 0;
  bool slots_known = true;
  for (auto m : list.modules) {
    if (m.clone && !m.any && !m.slot) slots_known = false;  // (an old line: built for a slot it doesn't name)
    if (m.slot) {  // (F4: the slot allocator holds each clone's slot; modules::Read already refused a slot named twice)
      const auto claim = slots::ClaimAt(m.slot, "module " + m.guest);
      if (claim != slots::Claim::kOk && claim != slots::Claim::kSame) {
        REXLOG_WARN("openhod: modules: {} left out: its clone slot 0x{:08X} is {}", m.guest, m.slot, slots::Text(claim));
        continue;
      }
    }
    registry.RegisterRecompiledModule(m.pe.c_str(), m.guest.c_str(), m.lib.c_str());
    fixed += m.clone && !m.any;
    any += m.clone && m.any;
    if (!m.player_owner.empty()) {  // (a player image; one with a slot claims it when a stage loads it:
                                    //  chars/modules_game.cpp)
      ++(m.any ? player_any : player_fixed);
      chars::modules::Image im;
      im.file = m.guest.substr(m.guest.find_last_of("/\\") + 1);
      im.base = m.player_slot;
      im.owner = m.player_owner;
      if (!m.player_owner.compare(0, 5, "tmpl:")) im.tmpl = m.player_owner.substr(5);
      chars::modules::GlobalHost().AddImage(im);
    }
    std::string file = m.guest.substr(m.guest.find_last_of("/\\") + 1);
    for (char& c : file) {
      if (c >= 'A' && c <= 'Z') c = static_cast<char>(c + 32);
    }
    g_module_files.insert(std::move(file));
    REXLOG_INFO("openhod: modules: registered {} -> {}", m.guest, m.lib);
  }
  // Modules that run at any address: the SDK takes memory for them in these ranges, in this order: below the game's
  // image, what the game's own heap never uses, the free slots; then in the game's heap, 0x40000000-0x6FFFFFFF.
  const auto ranges = slots::FreeRanges(slots_known);
  registry.AddModuleRange(ranges.front().low, ranges.front().high);
  for (const auto& r : guestroom::kRanges) {
    if (!r.game && r.modules) registry.AddModuleRange(r.lo, r.hi - 1);
  }
  for (size_t i = 1; i < ranges.size(); ++i) registry.AddModuleRange(ranges[i].low, ranges[i].high);
  if (fixed || any) {
    REXLOG_INFO("openhod: modules: {} enemy and shot module(s) run at any address, {} at the address they were built for",
                any, fixed);
  }
  if (player_fixed || player_any) {
    REXLOG_INFO("openhod: modules: {} player module(s) run at any address, {} at the address they were built for",
                player_any, player_fixed);
  }
}

// The window's title is set before the window opens, " - Instance <n>" included, at the title layer (harmonyrecomp_app.h
// OnConfigure). A title the player set in the file or on the command line is above that layer: kept as it is, and the log says so
// when it hides the number of an instance.
void TellOwnTitle() {
  const std::string suffix = WindowTitleSuffix();
  if (suffix.empty() || !g_settings) return;
  auto found = g_settings->Find("ui.title");
  if (!found || !*found || (*found)->GetText().ends_with(suffix)) return;
  REXLOG_WARN("openhod: instance: the player's own ui.title is kept (no \"{}\" after it)", suffix);
}

// The guest memory on a hook's thread; null before it is up
uint8_t* GuestBase() {
  const rex::ppc::BoundThread bound = rex::ppc::GetBoundThread();
  if (bound.base) return bound.base;
  auto* memory = REX_GUEST_MEMORY();
  return memory ? memory->GetView().GetVirtualMembase() : nullptr;
}
// The stage task's enter (order 1: after collision's table at 0, before the clone registry at 10): the level rules drop
// the records of the stage before (levelrules::StageEnter)
bus::Result OnLevelRulesStageEnter(bus::HookCall&, void*) {
  if (uint8_t* base = GuestBase()) levelrules::StageEnter(base);
  return bus::Result::kContinue;
}

// The stage task's enter / leave (order 0, always): the object heaps of a mod chapter's stage grow in guest memory the
// game never uses (objheap.h BeginStage); an official chapter (0-11) keeps the game's own heap. Which one it is the game
// only says in the task's update: levelrules/stagekind.h decides there, this only ends the stage before
bus::Result OnObjectHeapsStageEnter(bus::HookCall&, void*) {
  const rex::ppc::BoundThread bound = rex::ppc::GetBoundThread();
  stagekind::Enter(bound.ctx, bound.base);
  skeletons::StageEnd();  // (one whose leave was missed)
  nextchapter::StageEnd();
  listchain::StageStart();
  return bus::Result::kContinue;
}
// The end of stagekind::Chosen: the stage's chapter is known (a stage_start handler's hod.spawn_enemy asks for it, and
// the game API's stage_start comes now, so a client asking at once gets it)
void OnStageChosen() {
  skeletons::StageStart(GuestBase());  // (before the scripts, which may ask for it: hod.skeletons_go_on)
  nextchapter::StageChosen(GuestBase());  // (the same: hod.next_chapter)
  spawn::StageChosen();
  api::StageChosen();
}
bus::Result OnObjectHeapsStageLeave(bus::HookCall&, void*) {
  const rex::ppc::BoundThread bound = rex::ppc::GetBoundThread();
  stagekind::Leave(bound.ctx, bound.base);
  skeletons::StageEnd();
  nextchapter::StageEnd();
  listchain::StageEnd();  // (what the frames left out is logged, their further command lists go back: listchain.h)
  offscreen::StageEnd();  // (pictures outside the screen: offscreen.h)
  texpool::StageEnd();    // (the same for textures that could not be made: texpool.h)
  return bus::Result::kContinue;
}

// The stage task's enter / leave (order 2): a new stage run for the level events (rooms, once-per-run latches, a
// pending clear request; levelevents.h)
bus::Result OnLevelEventsStageEnter(bus::HookCall&, void*) {
  levelevents::StageEnter(GuestBase());
  return bus::Result::kContinue;
}
bus::Result OnLevelEventsStageLeave(bus::HookCall&, void*) {
  levelevents::StageLeave();
  return bus::Result::kContinue;
}
// The stage task's enter (order 3): a new stage run for the boss rooms (every room idle; bossroom.h)
bus::Result OnBossRoomsStageEnter(bus::HookCall&, void*) {
  bossroom::StageEnter();
  return bus::Result::kContinue;
}
// The stage task's leave (order 3): the boss rooms' camera lock and HP bar released (bossroom.h)
bus::Result OnBossRoomsStageLeave(bus::HookCall&, void*) {
  bossroom::StageLeave();
  return bus::Result::kContinue;
}
// The stage task's enter / leave (order 4): a new run for the music zones (no zone entered, nothing asked; musiczones.h)
bus::Result OnMusicZonesStageEnter(bus::HookCall&, void*) {
  musiczones::StageEnter();
  return bus::Result::kContinue;
}
bus::Result OnMusicZonesStageLeave(bus::HookCall&, void*) {
  musiczones::StageLeave();
  return bus::Result::kContinue;
}

void ConfigureEarly(rex::SettingsRegistry& settings);  // (below OnConfigure)

}  // namespace

void OnConfigure(rex::SettingsRegistry& settings) {
  g_settings = &settings;
  try {  // (never a game that can't start over the host)
    ConfigureEarly(settings);
  } catch (const std::exception& e) {
    EarlyLine(std::string("per-copy options stopped by an error (") + e.what() + ")");
  }
}

namespace {

void ConfigureEarly(rex::SettingsRegistry& settings) {
  const auto exe_dir = rex::platform::GetExecutableFolder();
  if (CheckProxy(exe_dir) == ProxyState::kOurs) {
    g_early_proxy = true;  // (the proxy does these itself; OnPostSetup says the host is off)
    return;
  }
  try {
    g_options = ReadCopyOptions(exe_dir, &ProcessEnv);
  } catch (const std::exception& e) {
    g_options = {};
    EarlyLine(std::string("options could not be read (") + e.what() + "): none used");
  }
  if (!g_options.instance_settings.empty()) {
    // (the title layer: the player's own --app.config_file still wins; the app's migration reads this file next)
    if (auto set = settings.SetText(rex::SettingLayer::kTitle, "app.config_file", U8(g_options.instance_settings));
        !set) {
      EarlyLine("instance settings: off (" + set.error().GetDescription() + ")");
    }
  }
  g_game_port.store(g_options.game_port, std::memory_order_relaxed);
  // The output device per copy (HOD_AUDIO_DEVICE / audio_device) is the SDK fork's apu.output_device: its SDL3 audio
  // driver opens that device when it loads, after OnConfigure (T-recomp-fork-sdk-copy-options). Locked: it beats the
  // player's own choice (Sound Settings' "Output device", HoD Tools' page) for this copy, is never saved over it, and the
  // row shows that it is fixed (T-recomp-fork-sound-output-device).
  // HOD_PAD / copy.txt "pad" is not read here on v0.14: the SDK fork's hid.only_pad setting serves it natively (phase
  // P5, src/controller_remap.cpp); HOD_PAD_OWNER waits for the scripted pad driver. The F3 padbox (B answers the
  // message box) is native in the SDK fork too: the prompt dialog's pad B (rexglue-sdk p6-padbox, SDK change 16).
  if (!g_options.audio_device.empty() || g_options.audio_default) {
    if (auto set = settings.SetText(rex::SettingLayer::kLock, "apu.output_device",
                                    g_options.audio_default ? std::string("default") : g_options.audio_device);
        !set) {
      EarlyLine("audio: off (apu.output_device refused: " + set.error().GetDescription() + ")");
    }
  }
}

}  // namespace

void OnPostSetup(const std::string& version, bool title_update) {
  g_title_update = title_update;
  g_version = version;
  bus::SetLog(&BusLog);
  REXLOG_INFO("openhod {} (mod host api {})", version, kApiVersion);  // (kits match this line as it is)
  {
    std::string features;
    for (const char* f : kFeatures) features += std::string(features.empty() ? "" : " ") + f;
    REXLOG_INFO("openhod: features: {}", features);
  }
  // The hooks are compiled in only by a title update 2 build (harmonyrecomp_config_tu2.toml includes them).
  REXLOG_INFO("openhod: hooks: {} declared, {}", kHookCount,
              title_update ? "compiled into the game (title update 2)" : "not compiled in (no title update 2)");
  const auto exe_dir = rex::platform::GetExecutableFolder();
  const ProxyState proxy = CheckProxy(exe_dir);
  try {
    g_inputs = ReadInputs(exe_dir, &ProcessEnv);
  } catch (const std::exception& e) {  // (never a game that can't start over a file it can't read)
    g_inputs = {};
    REXLOG_WARN("openhod: mod host: the Mod Loader's inputs could not be read ({}): treated as none", e.what());
  }
  g_state = Decide(g_inputs, proxy);
  if (proxy == ProxyState::kOther) {
    REXLOG_INFO("openhod: a dxgi.dll that is not the HoD proxy is next to the game (another program's): left alone");
  }
  FlushEarlyLog();
  TellOwnTitle();
  switch (g_state) {
    case State::kOffProxy:
      REXLOG_WARN(
          "openhod: mod host off: the HoD proxy (dxgi.dll) is next to the game. This build runs mods itself, so "
          "the proxy must go (the Mod Loader takes it away on a fork install); nothing is hooked twice");
      g_game_port.store(-1, std::memory_order_relaxed);
      g_options = {};
      return;
    case State::kStock:
      REXLOG_INFO("openhod: mod host: no Mod Loader inputs: stock game");
      return;
    case State::kInputs:
      break;
  }
  REXLOG_INFO("openhod: mod host: inputs: {}", g_inputs.Summary());
  if (g_early_proxy) {  // (the proxy went away between the two looks: the early options were left out)
    REXLOG_WARN("openhod: per-copy options off for this start (the HoD proxy was there when the game started)");
  }
  for (const auto& line : g_options.log) REXLOG_INFO("openhod: {}", line);
  if (g_options.game_port >= 0) {
    REXLOG_INFO("openhod: game_port: not used by this build (online is not built on ReXGlue v0.14 until F7)");
  }
  clones::Arm(exe_dir, title_update);
  if (title_update) standin::Arm();
  bosscopy::Arm(title_update);
}

// mods.loaded (game API 6): what the host took at this launch, copied under a lock (the API reads it on a game thread)
static std::mutex g_mods_mutex;
static hod::api::ModsInfo g_mods_info;

static hod::api::ModsInfo ModsNow() {
  std::lock_guard<std::mutex> lock(g_mods_mutex);
  return g_mods_info;
}

static void PublishMods() {
  hod::api::ModsInfo m;
  m.state = g_state == State::kOffProxy ? "off_proxy" : g_state == State::kInputs ? "inputs" : "stock";
  m.features = g_inputs.features;
  for (const auto& v : g_inputs.vars) {
    m.vars.push_back(v.first);
    if (v.first == "HOD_FEATURE_DATA") m.feature_data = v.second;
  }
  m.hodmods_files = g_inputs.hodmods_files;
  m.modules.assign(g_module_files.begin(), g_module_files.end());
  std::lock_guard<std::mutex> lock(g_mods_mutex);
  g_mods_info = std::move(m);
}

void OnTitleLaunch(rex::kernel::TitleRuntime& title) {
  g_module_files.clear();
  PublishMods();
  hod::api::SetModsSource(&ModsNow);
  {  // text.key / text.missing (textkeys.h): the mod text table and the lookup's port's notes
    static const hod::api::TextSource kText{
        [](const std::string& mod, const std::string& key) { return hod::textkeys::IdOf(mod, key); },
        [] {
          std::vector<hod::api::TextMissInfo> out;
          for (const auto& m : hod::textkeys::Misses()) out.push_back({m.id, m.code, m.caller, m.caller2, m.count});
          return out;
        },
        [] { return hod::textkeys::MissesDropped(); }};
    hod::api::SetTextSource(&kText);
  }
  // The game API's model: its boot check reads only (no hook, no write), so it runs with or without mods; off beside
  // the HoD proxy like the rest of the host.
  if (g_state != State::kOffProxy) {
    try {
      hod::api::model::Boot(title, g_title_update ? "tu2" : "base");
    } catch (const std::exception& e) {
      REXLOG_ERROR("openhod: api model: off (stopped by an error at boot: {})", e.what());
    }
    // The game API: armed only while a client is connected or a call is queued (no hook work otherwise)
    try {
      hod::api::Boot(g_version, g_title_update, kApiVersion, std::vector<std::string>(std::begin(kFeatures), std::end(kFeatures)));
    } catch (const std::exception& e) {
      REXLOG_ERROR("openhod: api: off (stopped by an error at boot: {})", e.what());
    }
  }
  // Tile map stages (tilemap_game.h): content, read with or without mods; off beside the HoD proxy
  if (g_state != State::kOffProxy) hod::tilemap::SetFileSystem(&title.GetFileSystem());
  hod::chars::palette::SetFileSystem(&title.GetFileSystem());  // (custom palettes: their files in memory)
  static rex::filesystem::IFileSystem* s_files = nullptr;      // (the record loader's: portraits past the 10th enemy)
  s_files = &title.GetFileSystem();
  hod::survivalarena::SetReader([](const std::string& path, uint8_t* head, size_t n, size_t* got, uint64_t* size) {
    if (!s_files->Stat(path)) return false;
    auto opened = s_files->Open(path, rex::filesystem::OpenOptions{});
    if (!opened || !opened->file) return false;
    *size = opened->file->GetInfo().size;
    auto r = opened->file->Read(std::span<uint8_t>(head, n), 0);
    *got = r ? size_t(*r) : 0;
    return bool(r);
  });
  hod::enemyrec::SetHasFile([](const std::string& path) { return s_files->Stat(path).has_value(); });
  if (g_state != State::kInputs) return;
  // The mods' item declarations (hodmods\items.json, written by the Mod Loader at each start): an item's declared
  // equipment-slot category (items_decl.h). Read before the game's main thread starts; without the file, none.
  try {
    std::string text;
    std::vector<hod::items::decl::Decl> decls;
    std::vector<std::string> log;
    if (hod::ids::ReadTextFile(rex::platform::GetExecutableFolder() / "hodmods" / "items.json", &text)) {
      hod::items::decl::Parse(text, &decls, &log);
      for (const auto& line : log) REXLOG_WARN("openhod: {}", line);
      size_t slots = 0;
      for (const auto& d : decls) slots += d.category >= 0 ? 1 : 0;
      REXLOG_INFO("openhod: items.json: {} slot declaration(s)", slots);
    }
    hod::items::decl::Set(decls);
    // the characters' skill sets (items.json "layouts": chars/sets.h); none: every character has 1
    hod::chars::sets::SetCounts({});  // (a Restart after the last mod went: the launch before's are gone)
    hod::chars::groups::SetLayouts({});
    if (!text.empty()) {
      std::vector<std::string> lay_log;
      auto counts = hod::chars::sets::ParseLayouts(text, &lay_log);
      for (const auto& line : lay_log) REXLOG_WARN("openhod: {}", line);
      size_t more = 0;
      for (const auto& [u, n] : counts) more += n > 1 ? 1 : 0;
      if (more) REXLOG_INFO("openhod: items.json: {} character(s) with more than 1 skill set", more);
      hod::chars::sets::SetCounts(std::move(counts));
      // a mod character's extra slot groups (the layouts' "groups": chars/groups.h)
      std::vector<std::string> grp_log;
      auto groups = hod::chars::groups::ParseLayouts(text, &grp_log);
      for (const auto& line : grp_log) REXLOG_WARN("openhod: {}", line);
      if (!groups.empty()) REXLOG_INFO("openhod: items.json: {} character(s) with extra slot groups", groups.size());
      hod::chars::groups::SetLayouts(std::move(groups));
    }
    // the mods' weapon categories in the equipment menu (items.json "weapon_categories", "menu_category", layouts'
    // "pages": items/wcat.h)
    if (!text.empty()) {
      hod::items::wcat::Data cats;
      std::vector<std::string> cat_log;
      hod::items::wcat::Parse(text, &cats, &cat_log);
      for (const auto& line : cat_log) REXLOG_WARN("openhod: {}", line);
      if (!cats.Empty())
        REXLOG_INFO("openhod: items.json: {} weapon categor(y/ies), {} weapon(s) listed under another page, {} "
                    "character(s) with category pages", cats.categories.size(), cats.items.size(), cats.paged.size());
      hod::items::wcat::Set(std::move(cats));
    }
    // weapons declared a glyph or a plain weapon for Shanoa (items.json "glyph": items/glyphw.h)
    if (!text.empty()) {
      hod::items::glyphw::Data gw;
      std::vector<std::string> gw_log;
      hod::items::glyphw::Parse(text, &gw, &gw_log);
      for (const auto& line : gw_log) REXLOG_WARN("openhod: {}", line);
      if (!gw.Empty()) REXLOG_INFO("openhod: items.json: {} weapon(s) with \"glyph\"", gw.glyph.size());
      hod::items::glyphw::Set(std::move(gw));
    }
    // copies of the game's skills, which fire the original's shot (items.json "shot_of": items/shotcopies.h)
    if (!text.empty()) {
      std::vector<hod::items::shots::Copy> copies;
      std::vector<std::string> copy_log;
      hod::items::shots::ParseCopies(text, &copies, &copy_log);
      for (const auto& line : copy_log) REXLOG_WARN("openhod: {}", line);
      if (!copies.empty()) REXLOG_INFO("openhod: items.json: {} cop(y/ies) with the original's shot", copies.size());
      hod::items::shots::SetCopies(copies);
    }
    const auto bindings = hod::items::decl::ShotBindings(decls);
    hod::items::shots::Set(bindings);
    hod::items::shots::SubscribeCopies();
    if (!bindings.empty()) REXLOG_INFO("openhod: items.json: {} shot binding(s)", bindings.size());
  } catch (const std::exception& e) {
    hod::items::decl::Set({});
    hod::items::shots::Set({});
    REXLOG_ERROR("openhod: items.json: not read ({}): no slot declarations", e.what());
  }
  // (each on its own: a failure in one leaves the other working; a file failure after the game folder's overlay was
  // laid can leave that one in place, so the message doesn't claim the game's own files)
  try {
    MountFiles(title);
  } catch (const std::exception& e) {
    REXLOG_ERROR("openhod: redirects: stopped by an error ({}): some or all of the mods' files are not served",
                 e.what());
  }
  try {
    RegisterModules(rex::platform::GetExecutableFolder(), title);
  } catch (const std::exception& e) {
    REXLOG_ERROR("openhod: modules: stopped by an error ({}): the modules not yet registered are left out",
                 e.what());
  }
  PublishMods();
  // The engine kind collision_shapes: its boot check runs the game's own probes on scratch memory, so it runs before
  // the behaviour engine arms the hub (the hub's one-time check of the game's code runs at the first call of an armed
  // hook and must see the real guest memory)
  try {
    collision::CheckBoot();
  } catch (const std::exception& e) {
    REXLOG_ERROR("openhod: collshapes: off (stopped by an error at boot: {})", e.what());
  }
  {
    bus::Owner* oh = bus::RegisterOwner("object heaps");
    stagekind::SetOnline(&::online::game::countsync::InNetGame);
    stagekind::SetAfterChosen(&OnStageChosen);
    bus::Subscribe(HookId::StageEnter, oh, 0, &OnObjectHeapsStageEnter);
    bus::Subscribe(HookId::StageLeave, oh, 1000, &OnObjectHeapsStageLeave);
  }
  // A level's rules in the game's own code (levelrules.h: hidden warp mirrors, boss rules, patrol paths): the kind
  // files named by HOD_FEATURES (before the behaviour engine: its hod.enemy_path asks the patrol paths); with one on,
  // the stage enter drops the records of the stage before
  try {
    levelrules::Boot();
    if (levelrules::MirrorsOn() || levelrules::BossRulesOn() || levelrules::PathsOn())
      bus::Subscribe(HookId::StageEnter, bus::RegisterOwner("levelrules"), 1, &OnLevelRulesStageEnter);
  } catch (const std::exception& e) {
    REXLOG_ERROR("openhod: levelrules: off (stopped by an error at boot: {})", e.what());
  }
  // The authors' "Can be grabbed" (grab_switch.h: kinds\enemy_grab.txt when HOD_FEATURES names enemy-grab); the grab's
  // own stage enter drops the placements of the stage before
  try {
    grab::BootSwitches();
  } catch (const std::exception& e) {
    REXLOG_ERROR("openhod: grab: kinds: enemy_grab off (stopped by an error at boot: {})", e.what());
  }
  // Level events (levelevents.h: room_changed, boss_defeated, stage_cleared, gimmick): the stage task's enter and
  // leave start a new run; the sources are the stage update's port and the message hook (subscribed when wanted)
  {
    bus::Owner* lev = bus::RegisterOwner("level events (stage)");
    bus::Subscribe(HookId::StageEnter, lev, 2, &OnLevelEventsStageEnter);
    bus::Subscribe(HookId::StageLeave, lev, 2, &OnLevelEventsStageLeave);
  }
  // Boss rooms (bossroom.h: kinds\boss_rooms.txt when HOD_FEATURES names boss-rooms): the stage enter starts a new run
  try {
    bossroom::Boot();
    if (bossroom::On()) {
      bus::Owner* br = bus::RegisterOwner("boss rooms");
      bus::Subscribe(HookId::StageEnter, br, 3, &OnBossRoomsStageEnter);
      bus::Subscribe(HookId::StageLeave, br, 3, &OnBossRoomsStageLeave);
    }
  } catch (const std::exception& e) {
    REXLOG_ERROR("openhod: boss rooms: off (stopped by an error at boot: {})", e.what());
  }
  // Music zones (musiczones.h: kinds\music_zones.txt, written by the Mod Loader for a build with "music-zones"): the
  // stage update's port checks them; the stage enter and leave start a new run
  try {
    musiczones::Boot();
    if (musiczones::On()) {
      bus::Owner* mz = bus::RegisterOwner("music zones");
      bus::Subscribe(HookId::StageEnter, mz, 4, &OnMusicZonesStageEnter);
      bus::Subscribe(HookId::StageLeave, mz, 4, &OnMusicZonesStageLeave);
    }
  } catch (const std::exception& e) {
    REXLOG_ERROR("openhod: music zones: off (stopped by an error at boot: {})", e.what());
  }
}

void OnTitleLaunchEngines(rex::kernel::TitleRuntime& title) {
  if (g_state != State::kInputs) return;
  // F5: the behaviour engine and the hub's features (the proxy boots them at its first module registration, before
  // the game's main thread: here the game is loaded and its main thread not started)
  try {
    behaviour::Boot(title, rex::platform::GetExecutableFolder().wstring());
  } catch (const std::exception& e) {
    REXLOG_ERROR("openhod: behaviour: off (stopped by an error at boot: {})", e.what());
  }
  // The engine kind collision_shapes in the game's collision code (after the behaviour engine: its cell_height
  // shapes need the mods it loaded)
  try {
    collision::Boot(title);
  } catch (const std::exception& e) {
    REXLOG_ERROR("openhod: collshapes: off (stopped by an error at boot: {})", e.what());
  }
}

void OnPostLaunchModule() {
  REXLOG_INFO("openhod: game launched: {} of {} hooks armed", bus::ArmedCount(), kHookCount);
}

void OnShutdown() {
  hod::api::Shutdown();
  for (int i = 0; i < kHookCount; ++i) {
    const auto s = bus::StatsOf(static_cast<HookId>(i));
    if (s.raised) {
      REXLOG_INFO("openhod: hook {}: raised {}, overlapped {}, consumed {}", kHooks[i].name, s.raised, s.overlapped,
                  s.consumed);
    }
  }
}

std::set<std::string> RegisteredModuleFiles() { return g_module_files; }

State CurrentState() { return g_state; }
const Inputs& CurrentInputs() { return g_inputs; }

int GamePortBase() { return g_game_port.load(std::memory_order_relaxed); }

std::string WindowTitleSuffix() {
  // (read at OnConfigure; empty beside the HoD proxy)
  return g_options.instance ? " - Instance " + std::to_string(g_options.instance) : "";
}

}  // namespace hod::host
