// OpenHoD online: starting and leaving (startup.cpp itself, over stub_sdk/, a fake vnet and fake parts). The Mod Loader's
// Leave works as soon as the pipe is up, which is before UPnP, a Steam lobby call and the session: a Leave in that time
// used to be forgotten, and every later one did nothing.
#include <cstdio>
#include <cstdlib>
#include <functional>
#include <string>
#include <thread>

#include "../game/startup.cpp"

static int g_failures = 0;
#define CHECK(cond, what)                                                          \
  do {                                                                             \
    if (!(cond)) std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, what), ++g_failures; \
  } while (0)

static std::function<void()> g_in_upnp, g_in_start;  // what happens while these run
static bool g_started = false, g_session = false, g_steam_leave = false, g_mapped = false;
static int g_starts = 0;
static online::game::pipe::Config g_pipe;

namespace rex::platform {
std::filesystem::path GetExecutableFolder() { return "."; }
}  // namespace rex::platform
namespace online {
namespace vnet {
bool Start(const Options&, const mesh::Admission&, link::Link*, std::string*) {
  ++g_starts;
  g_started = g_session = false;
  if (g_in_start) g_in_start();
  g_started = g_session = true;
  return true;
}
void Stop() { g_started = g_session = false; }
void LeaveSession() { if (g_started) g_session = false; }
bool Started() { return g_started; }
bool InSession() { return g_session; }
bool IsHost() { return true; }
std::string Failure() { return ""; }
bool JoinFailed() { return false; }
std::string JoinString() { return ""; }
void SetAdvertise(const std::string&, uint16_t) {}
uint32_t SelfAddress() { return 1; }
std::string SelfName() { return "me"; }
std::vector<mesh::Member> Members() { return {}; }
void SetNoticeSink(std::function<void(const std::string&)>) {}
void SetRefusedSink(std::function<void(const std::string&)>) {}
void SetModsSinks(std::function<std::string(const mesh::modmatch::Diff&, bool)>, std::function<void(const std::string&)>) {}
void SetFaults(const faults::Config&, uint64_t) {}
void SetTickHook(std::function<void()>) {}
}  // namespace vnet
namespace link { void SetGnsListenAddress(uint32_t) {} }
namespace side {
void SetCapabilities(const std::map<std::string, uint16_t>&) {}
void Enable() {}
void Disable() {}
bool Enabled() { return false; }
}  // namespace side
namespace game {
namespace steam_session {
bool Start(const LaunchOptions&, const mesh::Admission&, std::string*) {
  ++g_starts;
  g_steam_leave = false;
  if (g_in_start) g_in_start();
  g_started = g_session = true;
  return true;
}
void Stop() { g_started = false; }
void RequestLeave() { g_steam_leave = true; }
void RequestWho(LobbyKind) {}
LobbyKind Who() { return LobbyKind::kFriends; }
uint64_t Lobby() { return 0; }
}  // namespace steam_session
namespace code_session {
bool Start(const LaunchOptions&, const mesh::Admission&, std::string*, std::string*) { return false; }
void Stop() {}
void RequestLeave() {}
Status Look() { return {}; }
}  // namespace code_session
namespace upnp {
Result Map(uint16_t, std::function<void(const portmap::Event&)>) {
  if (g_in_upnp) g_in_upnp();
  g_mapped = true;
  Result r;
  r.mapped = true;
  r.external_ip = "1.2.3.4";
  r.external_port = 47661;
  return r;
}
void Unmap() { g_mapped = false; }
std::string LanAddress() { return ""; }
bool TestGateway(uint32_t*, uint16_t*) { return false; }
}  // namespace upnp
namespace pipe {
bool Start(const Config& c, std::string*) { g_pipe = c; return true; }
void Stop() {}
void Notice(const std::string&) {}
void Refused(const std::string&) {}
void HostMods(const std::string&) {}
bool SendLine(const std::string&) { return true; }
std::string Quote(const std::string& s) { return "\"" + s + "\""; }
}  // namespace pipe
namespace ctl {
void Enable(std::function<void(const std::string&)>, bool) {}
void Disable() {}
bool Queue(const std::string&, std::string*) { return true; }
void Flush(uint64_t) {}
std::string FailLine(const std::string&, const std::string&) { return ""; }
}  // namespace ctl
namespace lobby { void Start() {} void Stop() {} void SetBadHandler(void (*)(uint32_t, size_t)) {} }
#define PART(name) namespace name { void Arm(bool) {} void Disarm() {} }
uint32_t RoomHost() { return 0; }
PART(palsync) PART(modmsg) PART(enemywords) PART(chsync) PART(modsync) PART(idsync) PART(pred) PART(grabsync) PART(countsync) PART(seedwait) PART(chain)
PART(desync) PART(reltypes) PART(netframe) PART(nettap)
namespace looksync { void Arm() {} void Disarm() {} }
namespace unlocks { void Arm() {} void Disarm() {} }
namespace reltypes { void SetTypes(const std::set<int>&) {} }
namespace desync { uint16_t CapabilityVersion() { return 1; } }
#define ENDS(name) namespace name { void TitleEnded() {} void TitleLaunches() {} void NewLaunch() {} }
ENDS(gamesock) ENDS(hooks) ENDS(sessions)
}  // namespace game
}  // namespace online

using namespace online::game;

static void Launch(const char* online) {
  g_starts = 0;
  StartupInfo info;
  info.build = "2.04";
  info.args.online = online;
  info.args.upnp = "1";
  info.args.ipjoin = "1";
  Startup(info);
}
static bool Left() { return !g_started || !g_session || g_steam_leave; }

int main() {
  _putenv_s("HOD_LAUNCH_ID", "test");
  for (const char* online : {"ip-host", "steam-host"}) {
    std::printf("%s\n", online);
    g_in_upnp = g_in_start = nullptr;
    Launch(online);
    CHECK(g_starts == 1 && g_started && g_session && !LeftOnlineGame() && !Left(), "a start with no Leave");
    g_pipe.on_leave();
    CHECK(Left() && LeftOnlineGame(), "a Leave while it runs");
    // the title launched again in this process: a new start, not one that was left
    g_in_upnp = [] { g_pipe.on_leave(); };
    Launch(online);
    CHECK(g_starts == 0 || Left(), "a Leave during the router's answer");
    CHECK(LeftOnlineGame() && !g_mapped, "it was left, and the router's mapping went with it");
    g_in_upnp = nullptr;
    g_in_start = [] { g_pipe.on_leave(); };
    Launch(online);
    CHECK(g_starts == 1 && Left() && LeftOnlineGame(), "a Leave while the session is made");
    g_in_start = nullptr;
    Launch(online);
    CHECK(g_started && g_session && !LeftOnlineGame() && !Left(), "the next start is not left");
    g_pipe.on_leave();
    CHECK(Left(), "and Leave works in it");
  }
  // the kits' way: the start held back, and the Leave sent while the pipe says "starting"
  _putenv_s("HOD_TEST_ONLINE_START_MS", "400");
  Launch("ip-host");  // (nobody leaves: it only starts later)
  CHECK(g_started && g_session && !LeftOnlineGame(), "a start held back works");
  g_pipe = {};
  std::string state;
  std::thread kit([&] {
    std::this_thread::sleep_for(std::chrono::milliseconds(100));
    state = StateLine();
    OnLeave();
  });
  Launch("ip-host");
  kit.join();
  CHECK(state.find("\"starting\"") != std::string::npos, state.c_str());
  CHECK(LeftOnlineGame() && g_starts == 0, "a Leave while the start is held back");
  _putenv_s("HOD_TEST_ONLINE_START_MS", "");
  std::printf(g_failures ? "test_leave_start: %d FAILED\n" : "test_leave_start: OK\n", g_failures);
  return g_failures != 0;
}
