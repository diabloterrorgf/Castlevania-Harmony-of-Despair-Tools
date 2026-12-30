// OpenHoD: Discord Rich Presence and Join in the game (discord_game.h).

#include "discord_game.h"

#if defined(_WIN32)

#include <algorithm>
#include <atomic>
#include <ctime>
#include <iterator>
#include <mutex>
#include <random>
#include <vector>

#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <shellapi.h>

#include <rex/logging/log_category.h>

#include "../../hod/bus.h"
#include "../discord/discord_client.h"
#include "../discord/discord_rpc.h"
#include "../../hod/texts.h"
#include "../room/code.h"
#include "code_session.h"
#include "game.h"
#include "steam_session.h"
#include "vnet.h"

namespace online::game::discord_game {
namespace {

using hod::texts::Both;
using hod::texts::In;
using hod::texts::Msg;

namespace rpc = ::online::discord;

struct State {
  std::mutex mu;                              // the config (Start/Stop vs the client thread's join)
  Config config;
  std::atomic<bool> in_stage{false};
  std::atomic<bool> relaunching{false};
  std::atomic<bool> name_mods{true};
  int64_t start_unix = 0;
  uint64_t party_lobby = 0, party = 0;        // the client thread's: PartyOf
};

State& G() {
  static State* s = new State();  // never destroyed: the client thread may ask during process exit
  return *s;
}

void Log(const std::string& line) { REXLOG_INFO("[discord] {}", privacy::Private(line)); }

void Notice(Msg m, std::initializer_list<std::string_view> args = {}) {
  const hod::texts::Line line = hod::texts::Both(m, args);
  Log(line.log);
  std::function<void(const std::string&)> notice;
  {
    std::lock_guard lock(G().mu);
    notice = G().config.notice;
  }
  if (notice) notice(line.text);
}

hod::bus::Result OnStageEnter(hod::bus::HookCall&, void*) {
  G().in_stage.store(true);
  return hod::bus::Result::kContinue;
}

hod::bus::Result OnStageLeave(hod::bus::HookCall&, void*) {
  G().in_stage.store(false);
  return hod::bus::Result::kContinue;
}

// In an online game right now: false when the online start failed (playing offline) or the host was lost.
bool OnlineNow() {
  return vnet::Started() && vnet::Failure().empty() && (vnet::IsHost() || vnet::InSession());
}

// The Steam room's name for Discord: a random one for each room. The lobby's number would let anybody who sees the status into it.
uint64_t PartyOf(uint64_t lobby) {
  if (lobby && lobby != G().party_lobby) {
    std::random_device random;
    G().party_lobby = lobby;
    G().party = uint64_t{random()} << 32 | random();
  }
  return lobby ? G().party : 0;
}

rpc::Presence Build() {
  rpc::Presence p;
  p.in_stage = G().in_stage.load();
  p.start_unix = G().start_unix;
  if (OnlineNow()) {
    p.online = true;
    p.host = vnet::IsHost();
    const uint32_t self = vnet::SelfAddress();
    int members = 0;
    for (const auto& m : vnet::Members()) members += (m.online || (self != 0 && m.vaddr == self)) ? 1 : 0;
    p.members = std::max(1, members);
    p.lobby = steam_session::Lobby();
    p.party = PartyOf(p.lobby);
    p.joinable = p.lobby != 0 && steam_session::Open() && p.members < rpc::kMaxMembers;
    if (const code_session::Status room = code_session::Look(); !p.lobby && room.open && room::ReadCode(room.code, &p.code)) {
      p.party = room.party;
      p.joinable = p.members < rpc::kMaxMembers;
    }
    if (p.joinable && G().name_mods.load()) p.needs = vnet::ModTitles();
  }
  return p;
}

std::vector<std::wstring> Argv() {
  std::vector<std::wstring> out;
  int n = 0;
  if (LPWSTR* argv = CommandLineToArgvW(GetCommandLineW(), &n)) {
    for (int i = 0; i < n; ++i) out.emplace_back(argv[i]);
    LocalFree(argv);
  }
  // The exe by its full path: a start by a relative name would not resolve from Discord's folder.
  wchar_t exe[MAX_PATH * 4];
  const DWORD len = GetModuleFileNameW(nullptr, exe, static_cast<DWORD>(std::size(exe)));
  if (len > 0 && len < std::size(exe)) {
    if (out.empty()) out.emplace_back();
    out[0].assign(exe, len);
  }
  return out;
}

bool SetString(HKEY key, const wchar_t* name, const std::wstring& value) {
  const auto bytes = static_cast<DWORD>((value.size() + 1) * sizeof(wchar_t));
  return RegSetValueExW(key, name, 0, REG_SZ, reinterpret_cast<const BYTE*>(value.c_str()), bytes) == ERROR_SUCCESS;
}

// HKCU\Software\Classes\discord-<app id>: what Discord runs to start the game for a Join (as Discord's own
// discord-rpc library registers it). Only this user's keys; nothing else is written.
void Register(const std::string& app_id) {
  const std::vector<std::wstring> argv = Argv();
  if (argv.empty()) return;
  const std::wstring id(app_id.begin(), app_id.end());  // (digits only: ValidAppId)
  const std::wstring base = L"Software\\Classes\\discord-" + id;
  const std::wstring command = rpc::RelaunchCommandLine(argv, 0);
  bool ok = true;
  HKEY key = nullptr;
  if (RegCreateKeyExW(HKEY_CURRENT_USER, base.c_str(), 0, nullptr, 0, KEY_WRITE, nullptr, &key, nullptr) ==
      ERROR_SUCCESS) {
    ok &= SetString(key, nullptr, L"URL:Run game " + id + L" protocol");
    ok &= SetString(key, L"URL Protocol", L"");
    RegCloseKey(key);
  } else {
    ok = false;
  }
  if (RegCreateKeyExW(HKEY_CURRENT_USER, (base + L"\\DefaultIcon").c_str(), 0, nullptr, 0, KEY_WRITE, nullptr, &key,
                      nullptr) == ERROR_SUCCESS) {
    ok &= SetString(key, nullptr, rpc::QuoteArg(argv[0]));
    RegCloseKey(key);
  } else {
    ok = false;
  }
  if (RegCreateKeyExW(HKEY_CURRENT_USER, (base + L"\\shell\\open\\command").c_str(), 0, nullptr, 0, KEY_WRITE,
                      nullptr, &key, nullptr) == ERROR_SUCCESS) {
    ok &= SetString(key, nullptr, command);
    RegCloseKey(key);
  } else {
    ok = false;
  }
  if (!ok) Log("could not register the game's command for Discord (Join from a closed game won't start it)");
}

// Switched off: the keys above go again, when they start this game (another copy's stay).
void Unregister(const std::string& app_id) {
  const std::vector<std::wstring> argv = Argv();
  if (argv.empty()) return;
  const std::wstring base = L"Software\\Classes\\discord-" + std::wstring(app_id.begin(), app_id.end());
  std::wstring command(4096, L'\0');
  DWORD bytes = static_cast<DWORD>(command.size() * sizeof(wchar_t));
  if (RegGetValueW(HKEY_CURRENT_USER, (base + L"\\shell\\open\\command").c_str(), nullptr, RRF_RT_REG_SZ, nullptr, command.data(),
                   &bytes) != ERROR_SUCCESS)
    return;
  command.resize(std::char_traits<wchar_t>::length(command.c_str()));
  if (command.rfind(rpc::QuoteArg(argv[0]), 0) != 0) return;
  if (RegDeleteTreeW(HKEY_CURRENT_USER, base.c_str()) == ERROR_SUCCESS)
    Log("took the game's command for Discord out of the registry");
}

BOOL CALLBACK CloseOurWindow(HWND hwnd, LPARAM closed) {
  DWORD pid = 0;
  GetWindowThreadProcessId(hwnd, &pid);
  if (pid == GetCurrentProcessId() && IsWindowVisible(hwnd) && GetWindow(hwnd, GW_OWNER) == nullptr &&
      PostMessageW(hwnd, WM_CLOSE, 0, 0))
    *reinterpret_cast<bool*>(closed) = true;
  return TRUE;
}

// Starts a new game process into the Steam lobby, or (lobby 0) the room with this code, then closes this one as its window's close button does.
void Relaunch(uint64_t lobby, const std::string& code) {
  if (G().relaunching.exchange(true)) return;
  std::vector<std::pair<std::wstring, std::wstring>> folders;
  {
    std::lock_guard lock(G().mu);
    folders = G().config.folders;
  }
  std::wstring cmd = rpc::RelaunchCommandLine(rpc::WithSettings(Argv(), folders), lobby, code);
  // The new game is not the Mod Loader's launch: it must not take this one's pipe (startup.cpp, HOD_LAUNCH_ID).
  wchar_t launch_id[256];
  const DWORD id_len = GetEnvironmentVariableW(L"HOD_LAUNCH_ID", launch_id, static_cast<DWORD>(std::size(launch_id)));
  SetEnvironmentVariableW(L"HOD_LAUNCH_ID", nullptr);
  STARTUPINFOW si{};
  si.cb = sizeof(si);
  PROCESS_INFORMATION pi{};
  if (!CreateProcessW(nullptr, cmd.data(), nullptr, nullptr, FALSE, 0, nullptr, nullptr, &si, &pi)) {
    const DWORD error = GetLastError();
    if (id_len > 0 && id_len < std::size(launch_id)) SetEnvironmentVariableW(L"HOD_LAUNCH_ID", launch_id);
    G().relaunching.store(false);
    Notice(Msg::kDiscordFailed, {std::to_string(error)});
    return;
  }
  CloseHandle(pi.hThread);
  CloseHandle(pi.hProcess);
  Notice(Msg::kDiscordJoining);
  Log(lobby ? "restarted into Steam lobby " + std::to_string(lobby) + "; closing this game" : std::string("restarted into a room by code; closing this game"));
  // Discord may have just started this game for the Join: its window can still be on its way (up to 10 s).
  bool closed = false;
  for (int i = 0; i < 100 && !closed; ++i) {
    if (i > 0) Sleep(100);
    EnumWindows(&CloseOurWindow, reinterpret_cast<LPARAM>(&closed));
  }
  if (!closed) Log("found no window of this game to close");
}

// ACTIVITY_JOIN (the client's thread).
void OnJoin(const std::string& secret) {
  uint64_t lobby = 0;
  std::string code;
  if (!rpc::ParseJoinSecret(secret, &lobby) && !rpc::ParseCodeSecret(secret, &code)) {
    Log("Discord asked to join, but its secret is neither an OpenHoD Steam lobby nor a room code; ignored");
    return;
  }
  if (lobby ? steam_session::Lobby() == lobby : code_session::Look().code == room::ShowCode(code)) return;  // already there
  if (OnlineNow()) {
    Notice(Msg::kDiscordQuitFirst);
    return;
  }
  if (G().in_stage.load()) {
    Notice(Msg::kDiscordMenusFirst);
    return;
  }
  Relaunch(lobby, code);
}

}  // namespace

void Start(const Config& config) {
  Stop();
  {
    std::lock_guard lock(G().mu);
    G().config = config;
  }
  G().name_mods.store(config.name_mods);
  G().in_stage.store(false);  // (a title start: a stage the last title stopped in never said it was left)
  if (!config.enabled) {
    Log("off (harmony.discord_presence = false)");
    if (config.own_command && rpc::ValidAppId(config.app_id)) Unregister(config.app_id);
    return;
  }
  if (config.app_id.empty()) return;  // a test's start: nothing to say
  if (!rpc::ValidAppId(config.app_id)) {
    Log("off: harmony.discord_app_id is not a Discord application id (17 to 20 digits)");
    return;
  }
  static std::once_flag once;
  std::call_once(once, [] {
    G().start_unix = static_cast<int64_t>(std::time(nullptr));
    hod::bus::Owner* owner = hod::bus::RegisterOwner("discord presence");
    hod::bus::Subscribe(hod::HookId::StageEnter, owner, 9, &OnStageEnter);
    hod::bus::Subscribe(hod::HookId::StageLeave, owner, 9, &OnStageLeave);
  });
  if (config.own_command) Register(config.app_id);
  rpc::ClientConfig cc;
  cc.app_id = config.app_id;
  cc.pid = GetCurrentProcessId();
  cc.presence = &Build;
  cc.on_join = &OnJoin;
  cc.log = &Log;
  if (rpc::StartClient(cc)) Log("on (application " + config.app_id + ")");
}

void Stop() { rpc::StopClient(); }

}  // namespace online::game::discord_game

#else  // !_WIN32

// No Discord yet (discord_client.cpp): nothing is started, whatever the settings say.
namespace online::game::discord_game {

void Start(const Config&) {}
void Stop() {}

}  // namespace online::game::discord_game

#endif
