// OpenHoD online: a title started again in the same process (Exit Game, then the SDK's "Restart"), startup.cpp itself
// over fakes of the parts it starts. Run by src/online/tests/run_tests.cmd.
//
// B-fork-online-restart-stale: what the first start left (left the game, could not start) is not the second one's state,
// and everything the first one armed is taken down before the second arms it.
#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <string>
#include <utility>
#include <vector>

#include "../game/startup.cpp"

static int g_failures = 0;
#define CHECK(cond)                                               \
  do {                                                            \
    if (!(cond)) {                                                \
      std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); \
      ++g_failures;                                               \
    }                                                             \
  } while (0)

// ---- the fakes ----
static bool g_started = false, g_start_works = true;
static int g_leaves = 0, g_armed = 0, g_new_sockets = 0, g_new_sessions = 0, g_new_xnet = 0;
static std::filesystem::path g_first, g_second;
static std::string g_join, g_outside;  // the host's code; the router's outside address ("": it maps nothing)
static std::function<void(const std::string&)> g_notice_sink, g_refused_sink;
static std::vector<std::string> g_log;
static online::vnet::Options g_options;  // what vnet was started with
static std::string g_advertised;         // SetAdvertise

namespace rex::platform {
// (a name outside a Western Windows' code page: B-fork-unicode-file-name-crash)
std::filesystem::path GetExecutableFolder() { return L"C:/\u30B2\u30FC\u30E0"; }
}  // namespace rex::platform
namespace online::faults {
bool Parse(const std::string&, Config*, std::string*) { return false; }
std::string Describe(const Config&) { return ""; }
}  // namespace online::faults
namespace online::vnet {
bool Start(const Options& o, const mesh::Admission&, link::Link*, std::string* error) {
  g_options = o;
  g_first = o.id_file, g_second = o.id_file_second;
  if (!g_start_works) *error = o.join.empty() ? "Steam is not running" : "no answer from " + o.join.substr(0, o.join.find('#'));
  return g_started = g_start_works;
}
void PretendStarted() { g_started = true; }
void Stop() { g_started = false; }
void LeaveSession() { ++g_leaves; }
bool Started() { return g_started; }
bool InSession() { return g_started; }
bool IsHost() { return g_started; }
static std::string g_failure;
static bool g_join_failed = false;
std::string Failure() { return g_failure; }
bool JoinFailed() { return g_join_failed; }
std::string JoinString() { return g_join; }
void SetAdvertise(const std::string& ip, uint16_t port) { g_advertised = ip + ":" + std::to_string(port); }
std::string SelfName() { return "Player"; }
uint32_t SelfAddress() { return 1; }
std::vector<mesh::Member> g_members;
std::vector<mesh::Member> Members() { return g_members; }
bool LinkInfo(uint32_t, link::ConnId*, link::Info*) { return false; }
void SetNoticeSink(std::function<void(const std::string&)> f) { g_notice_sink = std::move(f); }
void SetRefusedSink(std::function<void(const std::string&)> f) { g_refused_sink = std::move(f); }
void SetModsSinks(std::function<std::string(const mesh::modmatch::Diff&, bool)>, std::function<void(const std::string&)>) {}
void SetFaults(const faults::Config&, uint64_t) {}
void SetTickHook(std::function<void()>) {}
}  // namespace online::vnet
namespace online::link {
void SetGnsListenAddress(uint32_t) {}
}
namespace online::side {
static bool g_on = false;
void SetCapabilities(const std::map<std::string, uint16_t>&) {}
void Enable() { g_on = true; }
void Disable() { g_on = false; }
bool Enabled() { return g_on; }
}  // namespace online::side
namespace online::game {
namespace pipe {
bool Start(const Config&, std::string*) { return true; }
void Stop() {}
static std::vector<std::string> g_notices;
void Notice(const std::string& text) { g_notices.push_back(text); }
void Refused(const std::string&) {}
void HostMods(const std::string&) {}
bool SendLine(const std::string&) { return true; }
std::string Quote(const std::string& s) { return "\"" + s + "\""; }
}  // namespace pipe
namespace ctl {
bool Queue(const std::string&, std::string*) { return true; }
std::string FailLine(const std::string&, const std::string&) { return ""; }
void Flush(uint64_t) {}
void Enable(std::function<void(const std::string&)>, bool) {}
void Disable() {}
}  // namespace ctl
namespace upnp {
static uint16_t g_outside_port = 47662;
static bool g_behind = false;
static std::function<void(const portmap::Event&)> g_port_event;
Result Map(uint16_t, std::function<void(const portmap::Event&)> changed) {
  Result r;
  g_port_event = std::move(changed);
  r.mapped = !g_outside.empty(), r.external_ip = g_outside, r.external_port = r.mapped ? g_outside_port : 0, r.by = "PCP", r.behind = g_behind;
  return r;
}
void Unmap() {}
std::string LanAddress() { return "192.168.1.2"; }
bool TestGateway(uint32_t*, uint16_t*) { return false; }
}  // namespace upnp
namespace steam_session {
static bool g_works = false;
static uint64_t g_lobby = 0;
static LobbyKind g_who = LobbyKind::kFriends;
bool Start(const LaunchOptions& o, const mesh::Admission&, std::string*) {
  if (g_works) vnet::PretendStarted(), g_lobby = 109775241234567890ull, g_who = o.lobby;
  return g_works;
}
void Stop() {}
void RequestLeave() {}
uint64_t Lobby() { return g_lobby; }
void RequestWho(LobbyKind who) { g_who = who; }
LobbyKind Who() { return g_who; }
}  // namespace steam_session
namespace code_session {
static bool g_works = false;
static Status g_status;
bool Start(const LaunchOptions&, const mesh::Admission&, std::string* word, std::string* error) {
  if (g_works) vnet::PretendStarted();
  else *word = "limit", *error = "room codes don't work right now", g_status.until = 1800000000;
  return g_works;
}
void Stop() {}
void RequestLeave() {}
Status Look() { return g_status; }
}  // namespace code_session
namespace lobby {
void Start() {}
void Stop() {}
void SetBadHandler(void (*)(uint32_t, size_t)) {}
}  // namespace lobby
// (as the real ones: armed once, until Disarm)
#define FAKE_PART(ns)                 \
  namespace ns {                      \
  static bool g_part = false;         \
  void Arm(bool) {                    \
    if (!g_part) g_part = true, ++g_armed; \
  }                                   \
  void Disarm() { g_part = false; }   \
  }
#define FAKE_PART0(ns)                \
  namespace ns {                      \
  static bool g_part = false;         \
  void Arm() {                        \
    if (!g_part) g_part = true, ++g_armed; \
  }                                   \
  void Disarm() { g_part = false; }   \
  }
FAKE_PART(idsync)
FAKE_PART(modsync)
FAKE_PART(chsync)
FAKE_PART0(unlocks)
FAKE_PART0(looksync)
FAKE_PART(palsync)
FAKE_PART(modmsg)
FAKE_PART(enemywords)
FAKE_PART(nettap)
FAKE_PART(netframe)
FAKE_PART(reltypes)
FAKE_PART(desync)
FAKE_PART(seedwait)
FAKE_PART(chain)
FAKE_PART(countsync)
FAKE_PART(grabsync)
FAKE_PART(pred)
namespace reltypes {
void SetTypes(const std::set<int>&) {}
}
namespace desync {
uint16_t CapabilityVersion() { return 1; }
}
namespace gamesock {
void NewLaunch() { ++g_new_sockets; }
void TitleEnded() {}
void TitleLaunches() {}
}
namespace sessions {
void NewLaunch() { ++g_new_sessions; }
void TitleEnded() {}
void TitleLaunches() {}
}
namespace hooks {
void NewLaunch() { ++g_new_xnet; }
void TitleEnded() {}
void TitleLaunches() {}
}
uint32_t g_room_host = 0;
uint32_t RoomHost() { return g_room_host; }
}  // namespace online::game

using namespace online;
using namespace online::game;
namespace privacy = online::privacy;

int main() {
  constexpr int kParts = 17;
  StartupInfo info;
  info.title_update = true;
  info.data_dir = "C:/data";

  // The first start of a process and an offline start: nothing to take down.
  NewLaunch();
  Startup(info);
  NewLaunch();
  CHECK(!StartRequested() && g_new_sockets == 0 && g_armed == 0);

  info.args.online = "ip-host";
  info.args.upnp = "false";
  info.args.port = "47662";
  Startup(info);
  CHECK(StartRequested() && g_armed == kParts);
  CHECK(g_first == std::filesystem::path(L"C:/\u30B2\u30FC\u30E0/online_peer_id_47662.txt"));
  CHECK(g_second == std::filesystem::path("C:/data/online_peer_id_47662.txt"));
  CHECK(StateLine().find("\"state\": \"listening\"") != std::string::npos);
  LeaveOnlineGame("test");
  CHECK(g_leaves == 1 && LeftOnlineGame() && StateLine().find("\"state\": \"failed\"") != std::string::npos);

  // The game API's host commands: the room's host, also when another PC hosts the group (SelfAddress is 1).
  const bool started = std::exchange(g_started, true);
  g_room_host = 1;
  CHECK(ApiIsHost());
  g_room_host = 2;
  CHECK(!ApiIsHost());
  g_room_host = 0;
  CHECK(!ApiIsHost());
  g_started = false;
  g_room_host = 1;
  CHECK(!ApiIsHost());
  g_started = started;

  // Exit Game, "Restart": online again, and it can be left again.
  NewLaunch();
  CHECK(!g_started && !StartRequested() && g_new_sockets == 1 && g_new_sessions == 1 && g_new_xnet == 1);
  Startup(info);
  CHECK(g_armed == 2 * kParts);
  CHECK(!LeftOnlineGame() && StateLine().find("\"state\": \"listening\"") != std::string::npos);
  LeaveOnlineGame("test");
  CHECK(g_leaves == 2);

  // A start that failed (Steam was not running), then a restart that works.
  NewLaunch();
  g_start_works = false;
  Startup(info);
  CHECK(StateLine().find("Steam is not running") != std::string::npos);
  NewLaunch();
  g_start_works = true;
  Startup(info);
  CHECK(StateLine().find("\"state\": \"listening\"") != std::string::npos && StateLine().find("error") == std::string::npos);
  NewLaunch();

  // The Online page's saved choice, and "Restart now" out of a start the Mod Loader made.
  {
    CHECK(Look().state == Now::State::kOff);
    StartupInfo saved;
    saved.title_update = true, saved.data_dir = "C:/data";
    saved.saved.play = "direct", saved.saved.port = "47662", saved.saved.router = false;
    Startup(saved);  // (a test's start)
    CHECK(!StartRequested() && Look().state == Now::State::kOff);
    NewLaunch();
    saved.saved.plain_start = true;
    Startup(saved);
    CHECK(StartRequested() && Look().state == Now::State::kOpen && !Look().by_starter && Look().host && Look().port == 47662);
    CHECK(!SetWho(LobbyKind::kPublic));  // (no Steam room)
    LeaveOnlineGame("test");
    CHECK(Look().state == Now::State::kLeft);
    NewLaunch();
    saved.args.online = "ip-host", saved.args.port = "47670";
    Startup(saved);
    CHECK(Look().by_starter && Look().port == 47670);
    NewLaunch();
    UseSavedFromNow();
    Startup(saved);
    CHECK(!Look().by_starter && Look().port == 47662);

    // How we reach another player, by the link and not by how that player came online (work/user_checks_1222 ST3: a third game
    // that joined a Steam host by its direct code said "Steam" of the host). We are vaddr 1.
    using Way = NowMember::Way;
    const auto member = [](uint32_t vaddr, link::Kind kind, bool direct) {
      mesh::Member m;
      m.index = static_cast<uint16_t>(vaddr);
      m.vaddr = vaddr;
      m.kind = kind;
      m.online = true;
      m.direct = direct;
      return m;
    };
    const auto ways = [] {
      std::vector<Way> out;
      for (const auto& m : Look().members)
        if (!m.self) out.push_back(m.way);
      return out;
    };
    const auto says = [](const char* link) { return StateLine().find(std::string("\"link\": \"") + link + "\"") != std::string::npos; };
    constexpr auto kIp = link::Kind::kIp, kSteam = link::Kind::kSteam;
    vnet::g_members = {member(1, kIp, false), member(2, kSteam, true), member(3, kSteam, false)};  // ST3's third game
    CHECK((ways() == std::vector<Way>{Way::kDirect, Way::kThroughHost}));
    CHECK(says("ip") && says("relay") && !says("steam"));
    vnet::g_members = {member(1, kSteam, false), member(2, kIp, true), member(3, kSteam, true)};  // its host
    CHECK((ways() == std::vector<Way>{Way::kDirect, Way::kSteam}));
    CHECK(says("ip") && says("steam") && !says("relay"));
    vnet::g_members = {member(1, kSteam, false), member(2, kSteam, true), member(3, kIp, false)};  // its Steam guest
    CHECK((ways() == std::vector<Way>{Way::kSteam, Way::kThroughHost}));
    CHECK(says("steam") && says("relay") && !says("ip"));
    vnet::g_members.clear();
    NewLaunch();
    saved.saved.play = "off";
    Startup(saved);
    CHECK(!StartRequested());
    NewLaunch();
    g_saved_only.store(false);
  }

  // A Steam host's line for the Mod Loader: who can join, and how each player is reached. The Mod Loader changes who.
  {
    StartupInfo steam;
    steam.title_update = true, steam.data_dir = "C:/data";
    steam.args.online = "steam-host", steam.args.lobby = "private";
    steam_session::g_works = true;
    Startup(steam);
    online::mesh::Member me, relay, straight, code, detour;
    me.vaddr = 1, me.online = true, me.index = online::mesh::kHostIndex, me.kind = online::link::Kind::kSteam;  // (as vnet starts a Steam host)
    relay.vaddr = 2, relay.online = relay.direct = true, relay.kind = online::link::Kind::kSteam, relay.ping_ms = 40, relay.loss = 0.0125f;
    straight = relay, straight.vaddr = 3, straight.loss = 0;
    code = relay, code.vaddr = 4, code.kind = online::link::Kind::kIp, code.loss = -1;
    detour = relay, detour.vaddr = 5, detour.direct = false;
    online::vnet::g_members = {me, relay, straight, code, detour};
    g_relayed = {2};
    const std::string line = StateLine();
    const auto has = [&](const char* text) { return line.find(text) != std::string::npos; };
    CHECK(has("\"who\": \"private\""));
    CHECK(has("\"link\": \"steam\", \"ping\": 40, \"relayed\": true, \"loss\": 12}"));
    CHECK(has("\"link\": \"steam\", \"ping\": 40, \"relayed\": false, \"loss\": 0}"));
    CHECK(has("\"link\": \"ip\", \"ping\": 40}"));
    CHECK(has("\"link\": \"relay\", \"ping\": 40, \"loss\": 12}"));
    OnWho("public");
    CHECK(StateLine().find("\"who\": \"public\"") != std::string::npos);
    OnWho("nobody");
    CHECK(StateLine().find("\"who\": \"public\"") != std::string::npos);
    steam_session::g_lobby = 0;  // (left: no room, nothing to change)
    OnWho("friends");
    CHECK(steam_session::g_who == LobbyKind::kPublic && StateLine().find("\"who\"") == std::string::npos);
    online::vnet::g_members.clear();
    g_relayed.clear();
    steam_session::g_works = false;
    NewLaunch();
  }

  // A room by code: the pages' fields, no port, no router; and why it failed, as a word.
  {
    StartupInfo code;
    code.title_update = true, code.data_dir = "C:/data";
    code.args.online = "code-host", code.args.roomserver = "http://127.0.0.1:8787";
    g_outside = "203.0.113.9";
    code_session::g_works = true;
    code_session::g_status = {"K7QM-4XTR-9BHD", "", 0, 1800000000, Now::Server::kOk};
    pipe::g_notices.clear();
    Startup(code);
    online::mesh::Member me, guest, detour;
    me.vaddr = 1, me.online = true, me.index = online::mesh::kHostIndex, me.kind = online::link::Kind::kCode;
    guest.vaddr = 2, guest.online = guest.direct = true, guest.kind = online::link::Kind::kCode, guest.ping_ms = 30;
    detour = guest, detour.vaddr = 3, detour.direct = false;
    online::vnet::g_members = {me, guest, detour};
    std::string line = StateLine();
    const auto has = [&](const char* text) { return line.find(text) != std::string::npos; };
    CHECK(has("\"mode\": \"code-host\", \"state\": \"in\", \"word\": \"\", \"until\": 0, \"ends\": 1800000000, \"server\": \"ok\", \"join\": \"K7QM-4XTR-9BHD\""));
    CHECK(has("\"link\": \"cloud\", \"ping\": 30}") && has("\"link\": \"relay\""));
    CHECK(!has("\"port\"") && !has("\"lan\"") && !has("203.0.113.9") && !has("192.168.") && pipe::g_notices.empty());
    Now now = Look();
    CHECK(now.code && !now.steam && !now.takes_direct && !now.lan_only && now.join == "K7QM-4XTR-9BHD" && now.members[1].way == NowMember::Way::kCloud);
    CHECK(!has("\"who\"") && !SetWho(LobbyKind::kPublic));   // (whoever has the code comes in)
    code_session::g_status.word = "limit", code_session::g_status.server = Now::Server::kLimit;
    line = StateLine();
    CHECK(has("\"state\": \"in\", \"word\": \"limit\"") && has("\"server\": \"limit\""));   // (a warning: the game goes on)
    online::vnet::g_members.clear();
    NewLaunch();

    code_session::g_works = false, code_session::g_status = {};
    pipe::g_notices.clear();
    Startup(code);
    line = StateLine();
    CHECK(has("\"state\": \"failed\", \"error\": \"room codes don't work right now\", \"word\": \"limit\", \"until\": 1800000000") && !has("\"join\"") && !has("\"server\""));
    CHECK(pipe::g_notices.size() == 1 && pipe::g_notices[0] == "Online did not start: Room codes don't work right now. Playing offline.");  // (texts.inc's)
    NewLaunch();

    // The code a guest starts with never stands in the log, however it was typed.
    g_log.clear();
    code.args.online = "code-join", code.args.join = "k7qm 4xtr-9bhd";
    Startup(code);
    for (const char* text : {"k7qm 4xtr-9bhd", "K7QM4XTR9BHD", "K7QM-4XTR-9BHD", "TR9BHD"})
      CHECK(online::privacy::Private(std::string("x ") + text + " y").find(text) == std::string::npos);
    NewLaunch();
    code_session::g_status = {};
    g_outside.clear();
  }

  // B-fork-room-join-fail-silent: why a start got into no game stands on the screen too, once, without an address or a key.
  {
    std::vector<std::string> screen;
    StartupInfo join;
    join.title_update = true, join.data_dir = "C:/data";
    join.screen = [&](const std::string& text) { screen.push_back(text); };
    join.args.online = "code-join", join.args.join = "K7QM-4XTR-9BHD", join.args.roomserver = "http://127.0.0.1:8787";
    code_session::g_works = false, code_session::g_status = {};
    pipe::g_notices.clear();
    Startup(join);
    CHECK(screen == pipe::g_notices && screen.size() == 1 && screen[0] == "Online did not start: Room codes don't work right now. Playing offline.");
    NewLaunch();

    // The host's answer after a start that worked; the other lines of the mesh, and a game that was left, say nothing there.
    const std::function<void(const std::string&)> to_screen = join.screen;
    const auto later = [&](const char* why, const char* word, bool failed, bool leave) {
      screen.clear();
      code_session::g_works = true, code_session::g_status = {};
      Startup(join);
      g_notice_sink("Other players reach you through the host: a relay");
      CHECK(screen.empty());
      if (leave) LeaveOnlineGame("test");
      vnet::g_failure = why, vnet::g_join_failed = failed, code_session::g_status.word = word;
      g_notice_sink(std::string("Could not join: ") + why);
      g_notice_sink("one more line");
      vnet::g_failure.clear(), vnet::g_join_failed = false;
      NewLaunch();
      return screen;
    };
    using Lines = std::vector<std::string>;
    CHECK((later("the host did not answer", "", true, false) == Lines{"Online did not start: the host did not answer. Playing offline."}));
    CHECK((later("could not reach the host", "", true, false) == Lines{"Online did not start: the host did not answer. Playing offline."}));
    hod::texts::SetLanguage(2);  // (the reason, too, is in the game's language)
    CHECK((later("could not reach the host", "", true, false) == Lines{"Online wurde nicht gestartet: Der Host hat nicht geantwortet. Du spielst offline."}));
    hod::texts::SetLanguage(0);
    CHECK((later("Turn on: Big Mod.", "", true, false) == Lines{"Online did not start: Turn on: Big Mod. Playing offline."}));
    CHECK((later("closed", "room_over", true, false) == Lines{"Online did not start: The host closed the room. Playing offline."}));
    CHECK((later(room::word::kRelayUnreachable, "", true, false) == Lines{"Online did not start: This network blocks room codes. Playing offline."}));
    CHECK(later("the link to the host was lost", "", false, false).empty());  // (it was in the game)
    CHECK(later("the host did not answer", "", true, true).empty());
    code_session::g_works = false, code_session::g_status = {};

    screen.clear();
    join.args.online = "ip-join", join.args.join = "203.0.113.7:47661#ABCDEFGHIJKLMNOPQRSTUVWX23";
    g_start_works = false;  // ("no answer from <the address>")
    Startup(join);
    CHECK(screen.size() == 1 && screen[0].find("Online did not start: ") == 0 && screen[0].find("203.0.113.7") == std::string::npos &&
          screen[0].find("ABCDEF") == std::string::npos);
    g_start_works = true;
    NewLaunch();
    CHECK(screen.size() == 1);
  }

  // "Forward the port" only when it helps: not on the address of a VPN or a second card (LanAddress is 192.168.1.2).
  for (const auto& [listen, told] : {std::pair{"", 1}, {"192.168.1.2", 1}, {"10.8.0.5", 0}, {"127.0.0.1", 0}}) {
    for (const char* upnp : {"false", "true"}) {
      pipe::g_notices.clear();
      info.args.listen = listen, info.args.upnp = upnp;
      Startup(info);
      CHECK(static_cast<int>(pipe::g_notices.size()) == told);
      CHECK(!told || pipe::g_notices[0].find("47662") != std::string::npos);
      NewLaunch();
    }
  }

  // The router's answer: another outside port, a port that moves or is lost while the game runs, a router behind another one.
  {
    using hod::texts::Msg;
    using hod::texts::Say;
    using Kind = portmap::Event::Kind;
    StartupInfo host;
    host.args.online = "ip-host", host.args.port = "47662", host.args.upnp = "true";
    g_outside = "203.0.113.7", upnp::g_outside_port = 50001;
    pipe::g_notices.clear();
    Startup(host);
    CHECK(g_options.advertise == "203.0.113.7" && g_options.advertise_port == 50001);
    CHECK(Look().outside_port == 50001 && Look().port == 47662 && !Look().lan_only && pipe::g_notices.empty());
    portmap::Mapping m;
    m.way = portmap::Way::kPcp, m.ip = 0xCB007108, m.port = 50002;
    upnp::g_port_event({Kind::kRestarted, m});
    CHECK(pipe::g_notices.empty());
    upnp::g_port_event({Kind::kMoved, m});
    CHECK(g_advertised == "203.0.113.8:50002" && Look().outside_port == 50002);
    CHECK(pipe::g_notices.size() == 1 && pipe::g_notices[0] == Say(Msg::kPortMoved));
    upnp::g_port_event({Kind::kLost, {}});
    CHECK(pipe::g_notices.size() == 2 && pipe::g_notices[1] == Say(Msg::kPortLost));
    upnp::g_port_event({Kind::kBack, m});
    CHECK(pipe::g_notices.size() == 3 && pipe::g_notices[2] == Say(Msg::kPortBack));
    NewLaunch();
    CHECK(Look().outside_port == 0);

    g_outside.clear(), upnp::g_behind = true, upnp::g_outside_port = 47662;
    pipe::g_notices.clear();
    Startup(host);
    CHECK(g_options.advertise == "192.168.1.2" && g_options.advertise_port == 0 && Look().outside_port == 0 && Look().lan_only);
    CHECK(pipe::g_notices.size() == 1 && pipe::g_notices[0].starts_with(Say(Msg::kPortBehind)) && pipe::g_notices[0].find("Steam") != std::string::npos &&
          pipe::g_notices[0].find("47662") == std::string::npos);
    NewLaunch();
    upnp::g_behind = false;
  }

  // B-fork-log-shows-address: no public address and no key in any line of an online start, as host and as joiner, up, refused, not
  // reached or with a code that can't be read. The player's own page and HoD Tools' pipe have the code whole.
  {
    const std::string key = "ABCDEFGHIJKLMNOPQRSTUVWX23", outside = "203.0.113.7", other = "198.51.100.20";
    g_stub_log = [](const std::string& line) { g_log.push_back(line); };
    const auto clean = [&] {
      bool ok = !g_log.empty();
      for (const auto& line : g_log)
        for (const std::string& word : {key, outside, other, std::string("abcdefghijkl"), std::string("76561198000001234")})
          if (line.find(word) != std::string::npos) ok = false, std::printf("  in the log: %s\n", line.c_str());
      return ok;
    };
    const auto logged = [&](const char* text) {
      return std::any_of(g_log.begin(), g_log.end(), [&](const std::string& line) { return line.find(text) != std::string::npos; });
    };
    privacy::SetFull(false);
    StartupInfo host;
    host.args.online = "ip-host", host.args.port = "47662", host.args.upnp = "true";
    g_outside = outside, g_join = outside + ":47662#" + key;
    Startup(host);
    CHECK(clean() && logged("it forwards UDP port 47662 to our port 47662 (by PCP; outside address <address ") && logged("join string <address "));
    CHECK(StateLine().find(g_join) != std::string::npos && Look().join == g_join);
    pipe::g_notices.clear();
    g_notice_sink("Ann (" + other + ":47661) lost the connection");
    g_refused_sink("76561198000001234 at " + other + ": wrong key " + key);
    CHECK(clean() && logged("Ann (<address ") && logged("wrong key <key>"));
    CHECK(pipe::g_notices.size() == 1 && pipe::g_notices[0].find(other) != std::string::npos);  // (what the player reads is whole)
    NewLaunch();
    g_outside.clear();

    StartupInfo guest;
    guest.args.online = "ip-join", guest.args.port = "47663";
    g_start_works = false, g_join.clear();
    for (const std::string& code : {other + ":47662#" + key, other + ":47662" + key, other + ":47662# " + key, "[2001:db8::5]:47662#" + key,
                                    other + ":47662#abcdefghijkl", other + " #" + key, "my-home.example.org:47662#" + key,
                                    "2001:db8::5:47662#" + key}) {
      g_log.clear();
      guest.args.join = code;
      Startup(guest);
      CHECK(clean() && logged("could not start"));
      CHECK(!logged("2001:db8") && !logged("my-home"));
      NewLaunch();
    }
    g_log.clear();
    guest.args.join = "friends";  // (no code at all: the word stays in later lines)
    Startup(guest);
    ONLINE_LOG("steam: who can join: friends");
    CHECK(logged("who can join: friends"));
    NewLaunch();
    g_start_works = true;

    // Our tests read the code out of the log (HOD_LOG_FULL=1).
    privacy::SetFull(true);
    g_log.clear(), g_join = "127.0.0.1:47662#" + key, host.args.upnp = "false";
    Startup(host);
    CHECK(logged(("join string " + g_join).c_str()));
    NewLaunch();
    privacy::SetFull(false);
    g_join.clear(), g_stub_log = nullptr;
  }

  if (g_failures) {
    std::printf("test_startup: %d failure(s)\n", g_failures);
    return 1;
  }
  std::printf("test_startup: all passed\n");
  return 0;
}
