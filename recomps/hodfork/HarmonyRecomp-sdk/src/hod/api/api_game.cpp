// OpenHoD game API in the running game (api_game.h).
#include "api_game.h"

#include <algorithm>
#include <atomic>
#include <cstdlib>
#include <mutex>
#include <string>

#include <rex/kernel/title_runtime.h>
#include <rex/logging/log_category.h>
#include <rex/ppc/context.h>
#include <rex/setting.h>
#include <rex/settings_registry.h>

#include "../behaviour/bh_guestcall.h"
#include "../behaviour/bh_host.h"
#include "../../online/game/members.h"
#include "../../ui_overlays.h"
#include "../inputs.h"
#include "../items/items_save.h"
#include "../play/scratch.h"
#include "../ports/chapters.h"
#include "api.h"
#include "api_ext.h"
#include "api_pipe.h"
#include "model/model_game.h"

namespace hod::api {

namespace {

std::once_flag g_once, g_pipe_once;
std::atomic<int> g_measure_client{0};
std::string g_version = "dev";
bool g_title_update = false;

void GameLog(const char* line) { REXLOG_INFO("{}", line); }

// The chapters past 32: the port's own section, so no guest byte is touched (chapters.h Locate) and no base is needed.
uint32_t ClearedAt(uint32_t chapter, uint32_t difficulty) { return chapters::kCleared + (chapter - 1) * 2 + difficulty; }
uint8_t ClearGet(uint32_t chapter, uint32_t difficulty) {
  return chapters::Load8(nullptr, 0, chapters::Field::Cleared, ClearedAt(chapter, difficulty));
}
void ClearSet(uint32_t chapter, uint32_t difficulty, uint8_t v) {
  chapters::Store8(nullptr, 0, chapters::Field::Cleared, ClearedAt(chapter, difficulty), v);
}
uint32_t ClearLast() { return std::max(99u, chapters::Highest()); }  // (99: the list's length before it had no end)
constexpr ChapterClears kClears{&ClearLast, &ClearGet, &ClearSet};
static_assert(chapters::kStock == 32);

bool CollisionLock(double ms) { return behaviour::CollisionLockFor(ms); }
void CollisionUnlock() { behaviour::CollisionUnlock(); }
bool GameLockHeld() { return behaviour::CollisionHeldHere(); }

// The commands' game calls (T-recomp-fork-api-commands): the game function on the drain's own thread and register
// file (the hook api_frame_end runs inside the game's frame update sub_82222C08), in a frame of its own below the
// caller's r1, every register put back afterwards (bh_guestcall.h, as the behaviour engine's hod.* actions call them).
bool GameCall(uint32_t fn, const uint64_t* args, int n, const double* f1_in, uint64_t* r3, double* f1_out) {
  auto* runtime = REX_RUNTIME();
  if (!runtime) return false;
  const auto found = runtime->FindFunction(fn);
  if (!found || !*found) return false;
  const rex::ppc::BoundThread bound = rex::ppc::GetBoundThread();
  if (!bound.ctx || !bound.base) return false;
  return behaviour::CallGuest(*bound.ctx, bound.base, reinterpret_cast<void (*)(void*, uint8_t*)>(*found), args, n,
                              r3, f1_in, f1_out, nullptr, nullptr, 0, fn);
}

bool GameRuns(uint32_t fn) {
  auto* runtime = REX_RUNTIME();
  if (!fn || !runtime) return false;
  const auto found = runtime->FindFunction(fn);
  return found && *found;
}

// GameCall with stack words (player.cast: 8244CA98's arguments at its caller's sp+92/+100/+108), as bytes of the
// frame bh_guestcall.h builds below the drain thread's r1.
bool GameCallStack(uint32_t fn, const uint64_t* args, int n, const double* f1_in, const StackWord* words, int nwords,
                   uint64_t* r3) {
  if (nwords < 0 || nwords > 4) return false;
  behaviour::CallByte frame[16];
  int nb = 0;
  for (int i = 0; i < nwords; i++) {
    if (words[i].off < 4 || words[i].off > 0xFC || (words[i].off & 3)) return false;
    for (int k = 0; k < 4; k++)
      frame[nb++] = {static_cast<uint8_t>(words[i].off + k), static_cast<uint8_t>(words[i].value >> (24 - 8 * k))};
  }
  auto* runtime = REX_RUNTIME();
  if (!runtime) return false;
  const auto found = runtime->FindFunction(fn);
  if (!found || !*found) return false;
  const rex::ppc::BoundThread bound = rex::ppc::GetBoundThread();
  if (!bound.ctx || !bound.base) return false;
  return behaviour::CallGuest(*bound.ctx, bound.base, reinterpret_cast<void (*)(void*, uint8_t*)>(*found), args, n,
                              r3, f1_in, nullptr, nullptr, frame, nb, fn);
}

// online.members: the fork's own member map (members.h: cached, any thread), never guest memory.
std::vector<MemberInfo> Members() {
  std::vector<MemberInfo> out;
  for (const auto& m : ::online::game::members::All()) {
    MemberInfo i;
    i.id = m.id;
    i.xuid = m.xuid;
    i.local = m.local;
    i.host = m.host;
    i.slot = m.slot;
    out.push_back(i);
  }
  return out;
}

// settings.get / settings.set (API 6): the SDK's settings registry, as its console reads and sets them.
const char* LayerName(rex::SettingLayer l) {
  switch (l) {
    case rex::SettingLayer::kDefault: return "default";
    case rex::SettingLayer::kTitle: return "title";
    case rex::SettingLayer::kFile: return "file";
    case rex::SettingLayer::kEnvironment: return "environment";
    case rex::SettingLayer::kCommandLine: return "command_line";
    case rex::SettingLayer::kRuntime: return "runtime";
    case rex::SettingLayer::kLock: return "lock";
  }
  return "?";
}

const char* ModeName(rex::SettingMode m) {
  switch (m) {
    case rex::SettingMode::kNormal: return "normal";
    case rex::SettingMode::kRequiresRestart: return "restart";
    case rex::SettingMode::kInitOnly: return "init_only";
    case rex::SettingMode::kLockedInGame: return "locked_in_game";
  }
  return "?";
}

SettingInfo InfoOf(const rex::SettingBase& s) {
  SettingInfo i;
  i.name = s.GetName();
  const rex::SettingEntry e = s.GetEntry();
  i.value = e.text;
  i.layer = LayerName(e.layer);
  i.default_value = s.GetDefaultText();
  i.mode = ModeName(s.GetConstraints().mode);
  i.no_save = s.GetConstraints().no_save;
  i.restart_pending = s.IsRestartPending();
  i.frozen = s.IsFrozen();
  return i;
}

std::vector<SettingInfo> SettingsGet(const std::string& name) {
  auto& reg = rex::GetSettingsRegistry();
  std::vector<SettingInfo> out;
  if (!name.empty()) {
    if (auto found = reg.Find(name); found && *found) {
      out.push_back(InfoOf(**found));
      return out;
    }
  }
  for (const rex::SettingBase* s : reg.Enumerate(name)) {
    if (s) out.push_back(InfoOf(*s));
  }
  return out;
}

bool SettingsSet(const std::string& name, const std::string& value, std::string* why) {
  auto& reg = rex::GetSettingsRegistry();
  if (auto found = reg.Find(name); (!found || !*found) && !reg.IsAlias(name)) {
    *why = "not found";
    return false;
  }
  // (this run only, at the command-line layer: SettingsRegistry::Save leaves that layer's entries as the file holds
  // them, so a value set here never reaches the player's config file at the game's next save; the Mod Loader writes
  // its file itself. A value the console, F11 or the project's lock set this run sits on a higher layer and wins.)
  if (auto set = reg.SetText(rex::SettingLayer::kCommandLine, name, value); !set) {
    *why = set.error().GetDescription();
    return false;
  }
  if (auto found = reg.Find(name); found && *found) {
    const rex::SettingEntry e = (*found)->GetEntry();
    if (e.layer > rex::SettingLayer::kCommandLine) {
      *why = std::string("held by the ") + LayerName(e.layer) + " layer (" +
             (e.layer == rex::SettingLayer::kLock ? "locked by the game" : "set in the game this run") + ")";
      return false;
    }
  }
  REXLOG_INFO("openhod: api: settings.set {} = {}", name, value);
  return true;
}

const SettingsSource kSettings{&SettingsGet, &SettingsSet, &harmony::ui::SettingsChangedInGame};

}  // namespace

void Boot(const std::string& openhod_version, bool title_update, int mod_host_api,
          const std::vector<std::string>& features) {
  // (once per process: after the SDK's title restart the model reads the new guest memory through the runtime)
  std::call_once(g_once, [&] {
    g_version = openhod_version;
    g_title_update = title_update;
    Identity id;
    id.openhod = openhod_version;
    id.build = title_update ? "tu2" : "base";
    id.mod_host_api = mod_host_api;
    id.features = features;
    id.save = [] {
      return std::string(::hod::play::scratch::StartMode() == ::hod::play::scratch::Mode::kScratch ? "scratch" : "real");
    };
    GameLocks locks;
    locks.collision_lock = &CollisionLock;
    locks.collision_unlock = &CollisionUnlock;
    locks.game_lock_held = &GameLockHeld;
    Configure(&model::Live(), std::move(id), locks, &GameLog);
    SetGuestCalls({&GameCall, &GameCallStack, &GameRuns});
    SetMembers(&Members);
    // API 6: the identity registry with the Compendium table, and the game's settings (mods.loaded's source is the
    // mod host's: host.cpp)
    SetIdsSource(RegistryIdsSource(&items::save::DormantItems, &items::save::DormantEquips));
    SetSettingsSource(&kSettings);
    SetChapterClears(&kClears);
    REXLOG_INFO("openhod: api: game api {}-{} ({} functions, {} events): {}", kApiOldest, kApiNewest, kFunctionCount,
                kEventCount,
                title_update ? "unarmed until a client connects or a call is queued"
                             : "its hooks are compiled into title update 2 builds only: calls are not answered");
    if (ProcessEnv("HOD_API_MEASURE") == "1") {
      g_measure_client.store(Connect());
      REXLOG_INFO("openhod: api: measure client connected (HOD_API_MEASURE=1): overlap lines every {} drains",
                  kOverlapEvery);
    }
  });
}

namespace {

// What the starter handed over, read once.
struct Handed {
  bool any = false, read = false, from_file = false;
  bool test = false;  // a test token was among them
  pipe::Tokens tokens;
  std::string launch_id, error;
};

Handed& TakeHanded() {
  static Handed handed = [] {
    Handed h;
    const std::string handle = ProcessEnv("HOD_API_TOKEN_PIPE");
    // (removed: the game's own children don't see the number)
#if defined(_WIN32)
    _putenv_s("HOD_API_TOKEN_PIPE", "");
#else
    unsetenv("HOD_API_TOKEN_PIPE");
#endif
    const std::string token_file = ProcessEnv("HOD_API_TOKEN_FILE");
    h.launch_id = ProcessEnv("HOD_LAUNCH_ID");
    h.any = !handle.empty() || !token_file.empty();
    if (!h.any) return h;
    h.from_file = handle.empty();
    h.read = h.from_file ? pipe::ReadTokensFromFile(token_file, &h.tokens, &h.launch_id, &h.error)
                         : pipe::ReadTokensFromHandle(handle, &h.tokens, &h.error);   // (read once, then gone)
    h.test = h.read && !h.tokens.test.empty();
    return h;
  }();
  return handed;
}

}  // namespace

bool TestStart() { return TakeHanded().test; }

void StartPipe(bool online_start, bool (*in_group)(), bool (*is_host)()) {
  std::call_once(g_pipe_once, [&] {
    SetOnline({in_group, is_host});
    Handed& handed = TakeHanded();
    if (!handed.any) {
      REXLOG_INFO("openhod: api pipe: off (no HOD_API_TOKEN_PIPE: the starter handed no tokens)");
      return;
    }
    pipe::Tokens tokens = std::move(handed.tokens);
    const std::string launch_id = handed.launch_id;
    std::string error = handed.error;
    const bool from_file = handed.from_file;
    if (!handed.read) {
      REXLOG_WARN("openhod: api pipe: off (the token {}: {})", from_file ? "file" : "pipe", error);
      return;
    }
    if (pipe::DropTestForOnline(&tokens, online_start))
      REXLOG_WARN("openhod: api pipe: the test token was dropped: an online start never serves test commands");
    if (!g_title_update) {
      REXLOG_INFO("openhod: api pipe: off (the game API's hooks are compiled into title update 2 builds only)");
      return;
    }
    if (launch_id.empty()) {
      REXLOG_WARN("openhod: api pipe: off (no HOD_LAUNCH_ID: no client could say hello)");
      return;
    }
    const int instance = std::atoi(ProcessEnv("HOD_INSTANCE").c_str());
    pipe::Config pc;
    pc.address = platform::local::AddressOf("openhod-api", instance);
    pc.debug_shell = from_file;
    pc.launch_id = launch_id;
    pc.tokens = std::move(tokens);
    pc.openhod = g_version;
    pc.log = &GameLog;
    const std::string grants = std::string("read") + (pc.tokens.control.empty() ? "" : ", control") +
                               (pc.tokens.test.empty() ? "" : ", test");
    const std::string address = pc.address.name;
    if (!pipe::Start(pc, &error)) {
      REXLOG_WARN("openhod: api pipe: off ({})", error);
      return;
    }
    REXLOG_INFO("openhod: api pipe: serving {} (grants this start: {})", address, grants);
  });
}

void Shutdown() {
  pipe::Stop();
  if (!g_measure_client.load() && !ClientCount()) return;
  const OverlapStats o = Overlap();
  REXLOG_INFO("openhod: api: at exit: {} drains since the last overlap line (stage update inside at {}, enemy think "
              "inside at {}), frame {}",
              o.drains, o.stage_busy_drains, o.enemy_busy_drains, Frame());
}

}  // namespace hod::api
