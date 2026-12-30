// OpenHoD: Discord's "in a stage" after a title start (discord_game.cpp itself; B-fork-discord-stage-after-stop): a title
// that stopped inside a stage and is started again in this process is in its menus. Discord's client, the online state and
// the hooks are the test's. Nothing is written into the registry.
#include <cstdio>
#include <functional>
#include <map>
#include <algorithm>
#include <string>
#include <tuple>
#include <vector>

#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>

static int g_registers = 0;
#define RegCreateKeyExW(...) (++g_registers, ERROR_ACCESS_DENIED)
#define RegSetValueExW(...) ERROR_ACCESS_DENIED
#define RegCloseKey(key) ((void)(key))
// (what an earlier start registered, for Unregister)
static std::wstring g_command, g_deleted;
static long TestGetValue(const wchar_t* key, wchar_t* out, unsigned long* bytes) {
  if (g_command.empty() || std::wstring(key).find(L"\\shell\\open\\command") == std::wstring::npos) return ERROR_FILE_NOT_FOUND;
  if (*bytes < (g_command.size() + 1) * sizeof(wchar_t)) return ERROR_MORE_DATA;
  std::copy(g_command.c_str(), g_command.c_str() + g_command.size() + 1, out);
  return ERROR_SUCCESS;
}
#define RegGetValueW(root, key, name, flags, type, out, bytes) TestGetValue(key, reinterpret_cast<wchar_t*>(out), bytes)
#define RegDeleteTreeW(root, key) (g_deleted = (key), ERROR_SUCCESS)
#include "../game/discord_game.cpp"

static int g_failures = 0;
#define CHECK(cond)                                               \
  do {                                                            \
    if (!(cond)) {                                                \
      std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); \
      ++g_failures;                                               \
    }                                                             \
  } while (0)

static online::discord::ClientConfig g_client;
static int g_clients = 0;
static std::map<hod::HookId, hod::bus::Handler> g_hooks;

namespace online::discord {
bool StartClient(const ClientConfig& c) {
  g_client = c;
  ++g_clients;
  return true;
}
void StopClient() {}
}  // namespace online::discord
namespace online::vnet {
static bool g_online = false;
static std::vector<std::string> g_titles;
bool Started() { return g_online; }
bool InSession() { return g_online; }
bool IsHost() { return g_online; }
std::vector<std::string> ModTitles() { return g_titles; }
std::string Failure() { return ""; }
uint32_t SelfAddress() { return 0; }
std::vector<mesh::Member> Members() { return {}; }
}  // namespace online::vnet
namespace online::game::steam_session {
static uint64_t g_lobby = 0;
static bool g_open = false;
uint64_t Lobby() { return g_lobby; }
bool Open() { return g_open; }
}  // namespace online::game::steam_session
namespace online::game::code_session {
static Status g_status;
Status Look() { return g_status; }
}  // namespace online::game::code_session
namespace hod::bus {
Owner* RegisterOwner(const std::string&) { return nullptr; }
bool Subscribe(HookId id, Owner*, int, Handler h, void*, Gate) {
  g_hooks[id] = h;
  return true;
}
}  // namespace hod::bus

static void Raise(hod::HookId id) {
  hod::bus::HookCall call{id, nullptr, 0};
  CHECK(g_hooks.count(id) == 1);
  if (g_hooks.count(id)) g_hooks[id](call, nullptr);
}

int main() {
  namespace dg = online::game::discord_game;
  dg::Config config;
  config.app_id = "123456789012345678";
  dg::Start(config);
  CHECK(g_clients == 1 && g_client.presence);
  if (!g_client.presence) return 1;
  CHECK(!g_client.presence().in_stage);
  Raise(hod::HookId::StageEnter);
  CHECK(g_client.presence().in_stage);
  Raise(hod::HookId::StageLeave);
  CHECK(!g_client.presence().in_stage);
  // the title stops with an error in a stage: no leave comes; "Restart" starts the next one
  Raise(hod::HookId::StageEnter);
  dg::Stop();
  dg::Start(config);
  CHECK(g_clients == 2 && !g_client.presence().in_stage);

  // The needed mods: only in a room that others can join, and only while they are to be named
  {
    using online::vnet::g_online, online::vnet::g_titles;
    using online::game::steam_session::g_lobby, online::game::steam_session::g_open;
    const std::vector<std::string> titles = {"Bats", "Skeletons"};
    g_titles = titles;
    CHECK(g_client.presence().needs.empty());  // solo
    g_online = true;
    CHECK(g_client.presence().online && g_client.presence().needs.empty());  // a direct game: no Steam room
    g_lobby = 5;
    CHECK(g_client.presence().needs.empty());  // a private room
    g_open = true;
    CHECK(g_client.presence().joinable && g_client.presence().needs == titles);
    // the room's name for Discord: random, the same while it is open, another one for the next room
    const uint64_t party = g_client.presence().party;
    CHECK(party != 0 && party != 5 && g_client.presence().party == party);
    g_lobby = 6;
    const uint64_t next = g_client.presence().party;
    CHECK(next != 0 && next != 6 && next != party);
    g_titles.clear();
    CHECK(g_client.presence().joinable && g_client.presence().needs.empty());  // no mod that must match
    g_titles = titles;
    dg::Stop();
    config.name_mods = false;
    dg::Start(config);
    CHECK(g_client.presence().joinable && g_client.presence().needs.empty());
    dg::Stop();
    config.name_mods = true;
    dg::Start(config);
    CHECK(g_client.presence().needs == titles);
    // A room by code: Join only when its host lets it be seen.
    g_lobby = 0, g_open = false;
    auto& room = online::game::code_session::g_status;
    room.code = "K7QM-4XTR-9BHD", room.party = 77, room.open = true;
    CHECK(g_client.presence().joinable && g_client.presence().code == "K7QM4XTR9BHD" && g_client.presence().party == 77 && g_client.presence().needs == titles);
    room.open = false;
    CHECK(!g_client.presence().joinable && g_client.presence().code.empty());
    room = {};
  }
  // Switched off: no client, and what this game registered goes; another copy's stays. A test's start (no id) does neither.
  wchar_t exe[MAX_PATH * 4];
  GetModuleFileNameW(nullptr, exe, static_cast<DWORD>(std::size(exe)));
  const std::wstring ours = online::discord::QuoteArg(exe) + L" --x=1", theirs = L"\"C:\\other\\harmonyrecomp.exe\"";
  for (const auto& [command, enabled, id, gone] : {std::tuple{ours, false, true, true}, {theirs, false, true, false}, {std::wstring(), false, true, false},
                                                   {ours, true, true, false}, {ours, false, false, false}, {ours, true, false, false}}) {
    g_command = command, g_deleted.clear(), g_clients = 0;
    config.enabled = enabled, config.app_id = id ? "123456789012345678" : "";
    dg::Start(config);
    CHECK(g_clients == (enabled && id ? 1 : 0));
    CHECK(gone ? g_deleted == L"Software\\Classes\\discord-123456789012345678" : g_deleted.empty());
  }
  // Another instance (Start Instance 2 to 6) leaves the player's own command alone, on or off.
  for (const bool enabled : {true, false}) {
    g_command = ours, g_deleted.clear(), g_clients = 0, g_registers = 0;
    config.enabled = enabled, config.app_id = "123456789012345678", config.own_command = false;
    dg::Start(config);
    CHECK(g_clients == (enabled ? 1 : 0) && g_registers == 0 && g_deleted.empty());
  }
  config.enabled = config.own_command = true;
  dg::Start(config);
  CHECK(g_registers > 0);
  std::printf("test_discord_game: %d failed\n", g_failures);
  return g_failures ? 1 : 0;
}
