// OpenHoD online (F7.4): starts and stops online for this game start (docs/research/F7_ONLINE.md §8, §9 in the HoD
// Tools repo). The mode comes from the hod.* settings (the Mod Loader's command line), else the F7.2 test variables
// (HOD_ONLINE, ...): launch.h. Offline starts touch nothing here.

#include <algorithm>
#include <atomic>
#include <cctype>
#include <charconv>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <format>
#include <functional>
#include <memory>
#include <mutex>
#include <set>
#include <string>
#include <thread>
#include <utility>
#include <vector>

#include <rex/platform/file.h>

#include "../mesh/mesh.h"
#include "chsync.h"
#include "chsync_game.h"
#include "unlocks.h"
#include "idsync_game.h"
#include "looksync.h"
#include "palsync_game.h"
#include "enemywords_game.h"
#include "modmsg_game.h"
#include "modsync_game.h"
#include "now.h"
#include "ctl.h"
#include "code_session.h"
#include "../room/code.h"
#include "../room/player_text.h"
#include "../room/server.h"
#include "desync.h"
#include "game.h"
#include "grabsync.h"
#include "chain.h"
#include "chain_game.h"
#include "countsync_game.h"
#include "grabsync_game.h"
#include "launch.h"
#include "lobby.h"
#include "netframe.h"
#include "nettap.h"
#include "reltypes.h"
#include "pipe.h"
#include "pred.h"
#include "pred_game.h"
#include "room.h"
#include "seedwait_game.h"
#include "sessions.h"
#include "side.h"
#include "../../hod/ids/officialdlc.h"
#include "../../hod/platform/platform.h"
#include "../../hod/spawn/spawn.h"
#include "../../hod/stageorder/stageorder.h"
#include "../../hod/texts.h"
#include "steam_session.h"
#include "linklog.h"
#include "upnp.h"
#include "vnet.h"

namespace online::game {
namespace {

std::string Env(const char* name) {
#if defined(_WIN32)
  char* value = nullptr;
  size_t size = 0;
  std::string out;
  if (_dupenv_s(&value, &size, name) == 0 && value) out = value;
  std::free(value);
  return out;
#else
  const char* value = std::getenv(name);
  return value ? value : "";
#endif
}

struct Run {
  std::mutex mu;
  LaunchOptions launch;
  bool steam = false;
  bool code = false;         // a room by code (code_session.h)
  bool lan_only = false;     // a host whose join string has its LAN address (the router opened no port)
  uint16_t outside_port = 0; // the router's port that leads to ours, 0 = none
  std::string failed;        // why online did not start (the pipe shows state "failed")
  std::string failed_word;   // ... and the word for it (a code room: room/code.h)
  std::atomic<bool> starting{false};
  std::atomic<bool> left{false};
  std::atomic<bool> requested{false};   // this start asked for online (StartRequested)
  bool pipe = false;
  std::function<void(const std::string&)> screen;  // StartupInfo::screen
  std::atomic<bool> told{false};  // this start's failure is on the screen
};

Run& R() {
  static Run* r = new Run();
  return *r;
}

// The Steam links that go through Valve's relays, by member: the pump thread's look (LogLinks) keeps it for Look().
std::mutex g_relayed_mu;
std::set<uint32_t> g_relayed;

std::atomic<bool> g_saved_only{false};  // UseSavedFromNow

// Whether our own link to member `m` is Steam's. Member::kind says how that player came online, not how we reach them: a Steam
// host is reached by IP from a player who joined by its direct code. Steam only between two players who are both on Steam.
bool BySteam(const std::vector<mesh::Member>& members, uint32_t self, const mesh::Member& m) {
  if (m.kind != link::Kind::kSteam) return false;
  for (const auto& me : members)
    if (me.vaddr == self && self != 0) return me.kind == link::Kind::kSteam;
  return true;
}

std::string Hex16(uint64_t v) {
  char buf[24];
  std::snprintf(buf, sizeof(buf), "%016llX", static_cast<unsigned long long>(v));
  return buf;
}

const char* WhoName(LobbyKind who) {
  return who == LobbyKind::kPrivate ? "private" : who == LobbyKind::kPublic ? "public" : "friends";
}

// The pipe's {"online": {...}} line (F7_ONLINE.md §9 item 3).
std::string StateLine() {
  LaunchOptions launch;
  {
    std::lock_guard lock(R().mu);
    launch = R().launch;
  }
  const Now now = Look();
  std::string state;
  switch (now.state) {
    case Now::State::kStarting: state = "starting"; break;
    case Now::State::kOpen: state = "listening"; break;
    case Now::State::kIn: state = "in"; break;
    case Now::State::kJoining: state = "joining"; break;
    default: state = "failed";
  }

  std::string out = "{\"online\": {\"mode\": " + pipe::Quote(ModeName(launch.net.mode)) +
                    ", \"state\": " + pipe::Quote(state);
  if (!now.why.empty()) out += ", \"error\": " + pipe::Quote(now.why);
  if (now.code) {
    out += ", \"word\": " + pipe::Quote(now.word) + ", \"until\": " + std::to_string(now.until) + ", \"ends\": " + std::to_string(now.ends);
    if (now.ending) out += ", \"ending\": true";
    using Server = Now::Server;
    if (now.server != Server::kNone)
      out += std::string(", \"server\": \"") + (now.server == Server::kOk ? "ok" : now.server == Server::kAway ? "away" : "limit") + "\"";
  }
  // Only to this player's own pipe; never into Steam lobby data (§4).
  if (!now.join.empty()) {
    out += ", \"join\": " + pipe::Quote(now.join);
    if (!now.code) out += std::string(", \"lan\": ") + (now.lan_only ? "true" : "false");
  }
  if (!now.code) out += ", \"port\": " + std::to_string(now.port);
  if (now.lobby) out += ", \"lobby\": " + pipe::Quote(std::to_string(now.lobby));
  if (now.lobby && now.host) out += ", \"who\": " + pipe::Quote(WhoName(now.who));
  out += ", \"members\": [";
  const uint32_t self = vnet::SelfAddress();
  std::set<uint32_t> relayed;
  {
    std::lock_guard lock(g_relayed_mu);
    relayed = g_relayed;
  }
  bool first = true;
  const auto members = vnet::Members();
  for (const auto& m : members) {
    const bool me = m.vaddr == self && self != 0;
    if (!m.online && !me) continue;  // left or lost: no longer listed (FOL3)
    std::string link;
    if (!me) link = !m.direct ? "relay" : now.code ? "cloud" : BySteam(members, self, m) ? "steam" : "ip";
    out += std::string(first ? "" : ", ") + "{\"name\": " + pipe::Quote(m.name) +
           ", \"peer\": " + pipe::Quote(Hex16(m.peer_id)) +
           ", \"host\": " + (m.index == mesh::kHostIndex ? "true" : "false") +
           ", \"self\": " + (me ? "true" : "false") + ", \"link\": " + pipe::Quote(link) +
           ", \"ping\": " + std::to_string(me ? 0 : m.ping_ms);
    if (link == "steam") out += std::string(", \"relayed\": ") + (relayed.count(m.vaddr) ? "true" : "false");
    // (lost packets in thousandths, rounded down: under 10 is under 1 %, as the Online page's QualityOf reads it; left out while unknown)
    if (!me && m.loss >= 0) out += ", \"loss\": " + std::to_string(static_cast<int>(m.loss * 1000));
    out += "}";
    first = false;
  }
  out += "]}}";
  return out;
}

void Leave(const std::string& why, const std::string& notice) {
  auto& r = R();
  if (r.left.exchange(true)) return;
  ONLINE_LOG("leaving the online game ({})", why);
  if (r.steam)
    steam_session::RequestLeave();
  else if (r.code)
    code_session::RequestLeave();
  else
    vnet::LeaveSession();
  pipe::Notice(notice);
}

// What becomes of the port the router holds open for us (portmap.h); the keeper's thread.
void OnPort(const portmap::Event& e) {
  using Kind = portmap::Event::Kind;
  using hod::texts::Msg;
  const std::string at = portmap::Ip4(e.now.ip);
  switch (e.kind) {
    case Kind::kRestarted:
      ONLINE_LOG("router: it was started again; it holds our port open again");
      break;
    case Kind::kBack:
      ONLINE_LOG("router: UDP port {} is open again", e.now.port);
      pipe::Notice(hod::texts::Say(Msg::kPortBack));
      break;
    case Kind::kLost:
      ONLINE_WARN("router: it no longer holds our port open ({})", e.now.why);
      pipe::Notice(hod::texts::Say(Msg::kPortLost));
      break;
    case Kind::kMoved: {
      {
        std::lock_guard lock(R().mu);
        R().launch.net.advertise = at;
        R().launch.net.advertise_port = R().outside_port = e.now.port;
      }
      vnet::SetAdvertise(at, e.now.port);
      ONLINE_LOG("router: UDP port {} at another address or port now (outside address {})", e.now.port, at);
      if (vnet::IsHost()) pipe::Notice(hod::texts::Say(Msg::kPortMoved));
      break;
    }
  }
}

// The router is behind another one: what else brings players from outside in.
std::string OtherWays() {
  using hod::texts::Msg;
#if defined(__ANDROID__)
  return hod::texts::Say(room::kRoomCodesReady ? Msg::kPortUseCodes : Msg::kPortOtherHost);
#else
  return hod::texts::Say(room::kRoomCodesReady ? Msg::kPortUseCodesSteam : Msg::kPortUseSteam);
#endif
}

void OnLeave() { Leave("asked by the Mod Loader", hod::texts::Say(hod::texts::Msg::kYouLeft)); }

// The Mod Loader's "Who can join" while a Steam room is open: this room only, nothing is saved. The pipe thread.
void OnWho(const std::string& value) {
  for (const LobbyKind who : {LobbyKind::kFriends, LobbyKind::kPrivate, LobbyKind::kPublic}) {
    if (value != WhoName(who)) continue;
    if (!SetWho(who)) ONLINE_LOG("the Mod Loader's who can join = {}: no Steam room of ours is open", value);
    return;
  }
  ONLINE_LOG("the Mod Loader's who can join is none of friends, private, public");
}

// F7.5: a control message from the Mod Loader for other players (ctl.h); the pipe thread.
void OnCtl(const std::string& value) {
  std::string why;
  if (ctl::Queue(value, &why)) return;
  // Only the destination's own characters go back (the client's text, never JSON-escaped here).
  std::string to;
  for (char c : value.substr(0, std::min<size_t>(value.find(':'), 16)))
    to += std::isalnum(static_cast<unsigned char>(c)) ? c : '?';
  ONLINE_LOG("a Mod Loader control message to '{}' was not sent: {}", to, why);
  pipe::SendLine(ctl::FailLine(to, why == ctl::kCodeRoom ? why : std::string()));
}

// The refusal for other game mods (modmatch.h): the host's player reads it after the joiner's name.
std::string ModsText(const mesh::modmatch::Diff& diff, bool for_host) {
  using hod::texts::Msg;
  std::string out = hod::texts::Say(for_host ? Msg::kModsNotYours : Msg::kModsNotHosts);
  const auto add = [&](Msg what, const std::vector<std::string>& titles) {
    if (!titles.empty()) out += " " + hod::texts::Say(what, {mesh::modmatch::Names(titles)});
  };
  add(for_host ? Msg::kModsTheyNeed : Msg::kModsTurnOn, diff.missing);
  add(for_host ? Msg::kModsTheyDrop : Msg::kModsTurnOff, diff.extra);
  add(Msg::kModsOther, diff.other);
#if !defined(__ANDROID__)  // (there is no HoD Tools there: the app's Online page says it itself)
  if (!for_host) out += " " + hod::texts::Say(Msg::kModsHowTo);
#endif
  return out;
}

// The game mods every player must have (kinds\mod_match.txt, modmatch.h); "" when there are none. False: the file is there
// and can't be read, so nobody could tell which mods this start has.
bool ReadMods(std::string* out) {
  const auto read = hod::platform::ReadWholeFile(hod::platform::KindFile("mod_match.txt"), mesh::modmatch::kMaxText, out);
  return read == hod::platform::FileRead::kOk || read == hod::platform::FileRead::kMissing;
}

// Why this start is in no online game, in the player's language where there is a sentence for it.
std::string NotStartedText(const std::string& why, const std::string& word) {
  std::string said = room::PlayerPhrase(word, 0);
  if (said.empty() && (why == "the host did not answer" || why == "could not reach the host"))  // (mesh.cpp's)
    said = hod::texts::Say(hod::texts::Msg::kHostNoAnswer);
  if (said.empty()) said = why;
  if (said.ends_with(".")) said.pop_back();
  return hod::texts::Say(hod::texts::Msg::kNotStarted, {said});
}

// On the screen too, once a start: a game that Discord's Join started has no Mod Loader that says it. Without addresses and keys
// (privacy.h): others may watch the screen, and the notice stands in the log.
void TellOnScreen(const std::string& text) {
  auto& r = R();
  std::function<void(const std::string&)> screen;
  {
    std::lock_guard lock(r.mu);
    screen = r.screen;
  }
  if (screen && !r.told.exchange(true)) screen(privacy::Private(text));
}

// The host's answer comes after the start: refused, not reached, no answer. The mesh's notices say it, on the pump thread.
void TellFailedJoin() {
  auto& r = R();
  if (r.left.load() || !vnet::JoinFailed()) return;
  bool code;
  {
    std::lock_guard lock(r.mu);
    code = r.code;
  }
  const std::string why = vnet::Failure();
  TellOnScreen(NotStartedText(why, why == room::word::kRelayUnreachable ? why : code ? code_session::Look().word : std::string()));
}

void Fail(const std::string& why, const std::string& word = {}) {
  {
    std::lock_guard lock(R().mu);
    R().failed = why;
    R().failed_word = word;
  }
  ONLINE_ERROR("could not start ({}): playing offline", why);
  const std::string text = NotStartedText(why, word);  // (in the player's language; the log keeps the English one)
  pipe::Notice(text);
  TellOnScreen(text);
}

std::string Ip4Text(uint32_t ip) {
  return std::format("{}.{}.{}.{}", ip >> 24, ip >> 16 & 255, ip >> 8 & 255, ip & 255);
}

// A direct code's key never stands in the log, wherever it turns up (privacy.h). One that can't be read as a code is taken whole: what
// is wrong with it may be the very sign before the key.
void KeepJoinOutOfLog(const std::string& join) {
  const size_t from = join.find_first_not_of(" \t\r\n");
  if (from == std::string::npos) return;
  const std::string text = join.substr(from, join.find_last_not_of(" \t\r\n") - from + 1);
  if (text.find_first_not_of("0123456789") == std::string::npos || text.starts_with("steam:")) {
    // (a Steam room: shortened. Twelve digits can be a room code, too)
    if (room::ReadCode(text, nullptr)) privacy::AddSecret(text);
    return;
  }
  if (std::string plain; room::ReadCode(text, &plain)) {
    for (const std::string& form : {text, plain, room::ShowCode(plain), room::KeyOf(plain)}) privacy::AddSecret(form);
    return;
  }
  std::string address, key;
  if (!mesh::ParseJoinString(text, &address, &key)) {
    // (a plain word in its place is no code: it would be taken out of every later line)
    if (text.size() >= 16 || text.find_first_of("0123456789") != std::string::npos) privacy::AddSecret(text);
    return;
  }
  privacy::AddSecret(key);
  privacy::AddSecret(text.substr(text.rfind('#') + 1));  // (as it was typed)
  const std::string host = address.substr(0, address.rfind(':'));
  if (host.find(':') == std::string::npos && host.find_first_not_of("0123456789.") != std::string::npos) privacy::AddHost(host);
}

// The tick hook that writes linklog.h's lines (on the pump thread, one look per second).
std::function<void()> LogLinks() {
  struct State {
    linklog::Log log;
    uint64_t next = 0;
  };
  return [st = std::make_shared<State>()] {
    const uint64_t now = static_cast<uint64_t>(std::chrono::duration_cast<std::chrono::milliseconds>(
        std::chrono::steady_clock::now().time_since_epoch()).count());
    if (now < st->next) return;
    st->next = now + linklog::kSampleEveryMs;
    std::vector<linklog::Peer> peers;
    std::set<uint32_t> relayed;
    const uint32_t self = vnet::SelfAddress();
    for (const auto& m : vnet::Members()) {
      if (m.vaddr == self || !m.online) continue;
      linklog::Peer p;
      p.vaddr = m.vaddr;
      p.name = m.name;
      p.through_host = !m.direct;
      vnet::LinkInfo(m.vaddr, &p.conn, &p.info);
      if (p.info.relayed) relayed.insert(m.vaddr);
      peers.push_back(std::move(p));
    }
    {
      std::lock_guard lock(g_relayed_mu);
      g_relayed = std::move(relayed);
    }
    for (const auto& line : st->log.Sample(now, peers)) ONLINE_LOG("{}", line);
  };
}

}  // namespace

Now Look() {
  auto& r = R();
  Now now;
  if (!r.requested.load()) return now;
  LaunchOptions launch;
  {
    std::lock_guard lock(r.mu);
    launch = r.launch;
    now.steam = r.steam;
    now.code = r.code;
    now.lan_only = r.lan_only;
    now.outside_port = r.outside_port;
    now.why = r.failed;
    now.word = r.failed_word;
  }
  now.by_starter = !launch.from_saved;
  now.port = launch.net.port;
  now.who = now.steam ? steam_session::Who() : launch.lobby;
  now.host = vnet::IsHost();
  const uint32_t self = vnet::SelfAddress();
  std::set<uint32_t> relayed;
  {
    std::lock_guard lock(g_relayed_mu);
    relayed = g_relayed;
  }
  const auto members = vnet::Members();
  for (const auto& m : members) {
    const bool me = m.vaddr == self && self != 0;
    // The mesh keeps a member who went offline in its roster (HoD decides when a player is gone): only online ones count.
    if (!m.online && !me) continue;
    NowMember n;
    n.name = m.name;
    n.self = me;
    n.host = m.index == mesh::kHostIndex;
    if (!me) {
      using Way = NowMember::Way;
      n.way = !m.direct ? Way::kThroughHost
              : now.code ? Way::kCloud
              : !BySteam(members, self, m) ? Way::kDirect
              : relayed.count(m.vaddr) ? Way::kSteamRelay : Way::kSteam;
      n.ping_ms = m.ping_ms;
      n.loss = m.loss;
    }
    now.members.push_back(std::move(n));
  }
  // Refused, host unreachable or lost: failed, with the mesh's reason (F7_ONLINE.md §9 item 3).
  if (now.why.empty() && !r.starting.load() && !r.left.load()) now.why = vnet::Failure();
  using State = Now::State;
  if (r.starting.load()) now.state = State::kStarting;
  else if (!now.why.empty()) now.state = State::kFailed;
  else if (r.left.load()) now.state = State::kLeft;
  else if (!vnet::Started()) now.state = State::kFailed;
  else if (now.host) {
    size_t online = 0;
    for (const auto& m : vnet::Members()) online += m.online ? 1 : 0;
    now.state = online > 1 ? State::kIn : State::kOpen;
  } else {
    now.state = vnet::InSession() ? State::kIn : State::kJoining;
  }
  if (now.code) {
    const code_session::Status room = code_session::Look();
    now.join = room.code;
    now.until = room.until;
    now.ends = room.ends;
    now.server = room.server;
    now.ending = room.ending;
    if (now.word.empty()) now.word = room.word;
    if (now.why == room::word::kRelayUnreachable) {  // (the link's own reason, which the mesh passed on)
      now.word = now.why;
      now.why = room::Meaning(now.word);
    }
  } else if (now.host) {
    now.join = vnet::JoinString();
    now.takes_direct = !now.join.empty();
  }
  if (now.steam) now.lobby = steam_session::Lobby();
  return now;
}

bool SetWho(LobbyKind who) {
  auto& r = R();
  std::lock_guard lock(r.mu);
  if (!r.steam || r.launch.net.mode != vnet::Mode::kSteamHost || !steam_session::Lobby()) return false;
  steam_session::RequestWho(who);
  return true;
}

void UseSavedFromNow() { g_saved_only.store(true); }

void LeaveOnlineGame(const std::string& why, const std::string& notice) { Leave(why, notice.empty() ? why : notice); }
bool LeftOnlineGame() { return R().left.load(); }

void TitleEnded() {
  gamesock::TitleEnded();
  hooks::TitleEnded();
  sessions::TitleEnded();
}

void Startup(const StartupInfo& info) {
  auto& r = R();
  // (the SDK's "Restart" launches the title again in this process: what the last run left does not count for this one)
  gamesock::TitleLaunches();
  hooks::TitleLaunches();
  sessions::TitleLaunches();
  r.left.store(false);
  r.told.store(false);
  {
    std::lock_guard lock(r.mu);
    r.screen = info.screen;
    r.failed.clear();
    r.failed_word.clear();
    r.lan_only = false;
    r.outside_port = 0;
  }
  LaunchOptions launch;
  std::string error;
  SavedOnline saved = info.saved;
  saved.only = g_saved_only.load();
  const bool parsed = ParseLaunch(info.args, &Env, &launch, &error, &saved);
  KeepJoinOutOfLog(info.args.join);
  KeepJoinOutOfLog(Env("HOD_JOIN"));
  if (parsed && launch.net.mode == vnet::Mode::kOff) {
    ONLINE_LOG("off (no hod.online / HOD_ONLINE{}): the XAM, XNet and socket calls go to the SDK",
                saved.plain_start || saved.only ? ", online.play off" : "");
    return;
  }
  r.requested.store(true);   // (also when the options were wrong: the game API refuses a test token either way)
  {
    std::lock_guard lock(r.mu);
    r.launch = launch;
    r.steam = launch.net.mode == vnet::Mode::kSteamHost || launch.net.mode == vnet::Mode::kSteamJoin;
    r.code = vnet::IsCode(launch.net.mode);
  }
  r.starting.store(true);

  // The pipe first, so a Mod Loader sees "starting" while a Steam lobby call runs.
  if (const std::string launch_id = Env("HOD_LAUNCH_ID"); !launch_id.empty()) {
    int instance = std::atoi(Env("HOD_INSTANCE").c_str());
    pipe::Config pc;
    pc.address = hod::platform::local::AddressOf("hodfork", instance);
    pc.launch_id = launch_id;
    pc.state = &StateLine;
    pc.on_leave = &OnLeave;
    pc.on_who = &OnWho;
    pc.on_ctl = &OnCtl;
    pc.on_poll = [] { ctl::Flush(); };
    std::string perr;
    if (pipe::Start(pc, &perr)) {
      r.pipe = true;
    } else {
      ONLINE_WARN("no pipe for the Mod Loader: {}", perr);
    }
  }

  if (!parsed) {
    r.starting.store(false);
    return Fail(error);
  }

  if (launch.net.id_file.empty()) {
    // The peer id stays the same between starts of this copy, so a relaunched player is the same member (Dojutsu
    // item 5) and keeps its XUID. Per port: instances started from one folder (Start Instance: 47661+n) stay apart.
    launch.net.id_file = rex::platform::GetExecutableFolder() /
                         ("online_peer_id_" + std::to_string(launch.net.port) + ".txt");
    if (!info.data_dir.empty()) launch.net.id_file_second = info.data_dir / launch.net.id_file.filename();
  }

  // Where others reach us by IP: HOD_ADVERTISE, else the port the router opens (upnp.h), else (a Mod Loader host) the LAN
  // address with a "forward the port" notice.
  const bool host = launch.net.mode == vnet::Mode::kIpHost || launch.net.mode == vnet::Mode::kSteamHost;
  const bool listens_ip = launch.net.mode == vnet::Mode::kIpHost || launch.net.mode == vnet::Mode::kIpJoin ||
                          launch.ipjoin;
  if (listens_ip && launch.net.advertise.empty()) {
    bool lan = true;  // others reach us at our address in the router's network
    bool behind = false;
    // The router forwards to our LAN address: no use when we listen on another one only (a VPN, a second card).
    if (launch.listen_ip4 != 0 && upnp::LanAddress() != Ip4Text(launch.listen_ip4)) {
      lan = false;
      if (launch.upnp && !upnp::TestGateway()) {
        launch.upnp = false;
        ONLINE_LOG("router: not asked, listening on {} only", Ip4Text(launch.listen_ip4));
      }
    }
    if (launch.upnp) {
      const upnp::Result u = upnp::Map(launch.net.port, &OnPort);
      if (u.stale_removed > 0)
        ONLINE_LOG("router: removed {} mapping(s) a crashed OpenHoD had left there", u.stale_removed);
      behind = u.behind;
      if (u.mapped && !u.external_ip.empty()) {
        launch.net.advertise = u.external_ip;
        launch.net.advertise_port = u.external_port;
        ONLINE_LOG("router: it forwards UDP port {} to our port {} (by {}; outside address {})", u.external_port, launch.net.port, u.by, u.external_ip);
        std::lock_guard lock(r.mu);
        r.outside_port = u.external_port;
      } else {
        ONLINE_LOG("router: no port opened ({})", u.mapped ? "it gave no outside address" : u.note);
      }
    }
    if (launch.net.advertise.empty() && host && (launch.ByPlayer() || launch.listen_ip4 != 0)) {
      launch.net.advertise = launch.listen_ip4 != 0 ? Ip4Text(launch.listen_ip4) : upnp::LanAddress();
      if (!launch.net.advertise.empty()) {
        std::lock_guard lock(r.mu);
        r.lan_only = true;
      }
      // (on 127.x.x.x only this PC can join, on a VPN's or a second card's address those in its network: nothing to forward)
      if (!launch.net.advertise.empty() && launch.ByPlayer() && (lan || behind)) {
        using hod::texts::Msg;
        pipe::Notice(behind ? hod::texts::Say(Msg::kPortBehind) + " " + OtherWays()
                            : hod::texts::Say(Msg::kForwardPort, {std::to_string(launch.net.port)}));
      }
    }
  }
  {
    std::lock_guard lock(r.mu);
    r.launch = launch;
  }

  // Kits only (never a --hod.* setting): the state stays "starting" this long, as while a router or Steam answers.
  if (const std::string hold = Env("HOD_TEST_ONLINE_START_MS"); !hold.empty()) {
    const int ms = std::clamp(std::atoi(hold.c_str()), 0, 30000);
    ONLINE_LOG("test: the start waits {} ms (HOD_TEST_ONLINE_START_MS)", ms);
    std::this_thread::sleep_for(std::chrono::milliseconds(ms));
  }

  // Leave works from the moment the pipe is up; there was nothing to leave yet (Leave), so it is looked at here.
  if (r.left.load()) {
    upnp::Unmap();
    r.starting.store(false);
    ONLINE_LOG("left before online was up: playing offline");
    return;
  }

  mesh::Admission admission;
  admission.build = info.build;
  admission.dlc = hod::ids::DlcSetText(info.dlc);
  admission.fork = info.fork_version;
  admission.modset = launch.net.modset;
  if (!ReadMods(&admission.mods)) {
    upnp::Unmap();
    r.starting.store(false);
    return Fail("the list of this PC's game mods (mod_match.txt) could not be read: start the game again from HoD Tools (Mod Loader)");
  }

  vnet::SetNoticeSink([](const std::string& text) {
    ONLINE_WARN("{}", text);
    pipe::Notice(text);
    TellFailedJoin();
  });
  vnet::SetRefusedSink([](const std::string& text) {
    ONLINE_WARN("refused a joiner: {}", text);
    pipe::Refused(text);
  });
  vnet::SetModsSinks(&ModsText, [](const std::string& list) {
    ONLINE_LOG("refused for its game mods: the host's list has {} bytes", list.size());
    pipe::HostMods(list);
  });
  // R1 H9 test faults: kits only, from HOD_FAULTS (never a --hod.* setting); off unless set.
  if (const std::string spec = Env("HOD_FAULTS"); !spec.empty()) {
    faults::Config fc;
    std::string why;
    if (faults::Parse(spec, &fc, &why)) {
      vnet::SetFaults(fc, static_cast<uint64_t>(std::chrono::steady_clock::now().time_since_epoch().count()));
      ONLINE_LOG("test faults on (HOD_FAULTS): {}", faults::Describe(fc));
    } else {
      ONLINE_WARN("{}; no test faults", why);
    }
  }
  link::SetGnsListenAddress(launch.listen_ip4);
  if (listens_ip && launch.listen_ip4 != 0)
    ONLINE_LOG("IP joiners: listening on {} only (hod.listen)", Ip4Text(launch.listen_ip4));
  vnet::SetTickHook(LogLinks());
  std::string word;
  const bool ok = r.steam  ? steam_session::Start(launch, admission, &error)
                  : r.code ? code_session::Start(launch, admission, &word, &error)
                           : vnet::Start(launch.net, admission, nullptr, &error);
  r.starting.store(false);
  if (!ok) {
    upnp::Unmap();
    if (r.left.load()) {  // (the player didn't want to wait: no failure)
      ONLINE_LOG("left before online was up: playing offline");
      return;
    }
    return Fail(error, word);
  }
  KeepJoinOutOfLog(vnet::JoinString());
  if (r.left.load()) {  // (a Leave while the start above ran: it may have come before there was a session to leave)
    if (r.steam)
      steam_session::RequestLeave();
    else if (r.code)
      code_session::RequestLeave();
    else
      vnet::LeaveSession();
  }
  lobby::SetBadHandler([](uint32_t from, size_t size) {
    static std::atomic<int> logged{0};
    if (logged.fetch_add(1) < 20) ONLINE_LOG("a malformed room list from {:08X} ({} bytes): dropped", from, size);
  });
  lobby::Start();
  // F7.5: the Mod Loaders' control messages (setup summaries, the host's list for "Match the host's setup").
  if (r.pipe) ctl::Enable([](const std::string& line) { pipe::SendLine(line); }, r.code);  // (a room by code passes no mods or chapters on)
  // The R1 side channel (H1, H4, H5): up for every online start, so members learn each other's capabilities; R1
  // adds "r1" (title update 2 builds: the desync check, desync.h). (Its handlers live in vnet's tables: on before a
  // Steam start's mesh, too.)
  if (info.title_update)
    side::SetCapabilities(
        {{"side", 1}, {"r1", desync::CapabilityVersion()}, {chsync::kCapability, chsync::kVersion},
         {pred::kCapability, pred::kVersion}, {hod::spawn::kCapability, hod::spawn::kVersion},
         {hod::stageorder::kCapability, hod::stageorder::kVersion}, {chain::kCapability, chain::kVersion},
         {grabsync::kCapability, grabsync::kCapabilityVersion}});
  else side::SetCapabilities({{"side", 1}});
  side::Enable();
  idsync::Arm(info.title_update);  // (characters and items by UUID, idsync.h: armed first, chsync sends its tables)
  modsync::Arm(info.title_update);  // (a script mod's messages find the same mod on every PC, modsync.h)
  modmsg::Arm(info.title_update);  // (what those mods send, of any size, modmsg.h: side channel kind 12)
  enemywords::Arm(info.title_update);  // (script enemies: what their owners decide, enemywords.h: R1 payload kind 6)
  chsync::Arm(info.title_update);  // (chapters by UUID: each PC keeps its own numbers, chsync.h)
  unlocks::Arm();  // (what each member has open, unlocks.h: member masks from this start only)
  looksync::Arm();  // (the looks players wear, looksync.h)
  palsync::Arm(info.title_update);  // (the colors of custom palettes, palsync.h: side channel kind 11)
  nettap::Arm(info.title_update);  // (R1's game taps, H3/H7/H8/H9: with no tap set they only count)
  netframe::Arm(info.title_update);  // (R1 H2: the net frame and its clock exchange with the other members)
  reltypes::Arm(info.title_update);  // (R1 H6: receives always; sends only once R1 calls reltypes::SetTypes)
  desync::Arm(info.title_update);  // (R1 step 1: the desync fingerprint; it drains the side channel each frame)
  seedwait::Arm(info.title_update);  // (a guest's wait for the host's stage start has an end)
  chain::Arm(info.title_update);  // (a cleared chapter leads the room into another, chain.h: side channel kind 14)
  countsync::Arm(info.title_update);  // (one enemy count for every PC, settled at the stage's start)
  grabsync::Arm(info.title_update);  // (enemies held and thrown by players; the desync check drives it)
  pred::Arm(info.title_update);  // (R1 step 6: record stamps, remote-player prediction, measurements; pred_game.h)
  // R1 H6 for kits until R1 exists: HOD_R1_TYPES=3,9,16 (never a --hod.* setting); every member must run a build
  // with H6 (any build with reltypes receives them).
  if (const std::string spec = Env("HOD_R1_TYPES"); !spec.empty()) {
    std::set<int> types;
    size_t at = 0;
    while (at <= spec.size()) {
      const size_t comma = std::min(spec.find(',', at), spec.size());
      const std::string item = spec.substr(at, comma - at);
      int t = -1;
      const auto [end, ec] = std::from_chars(item.data(), item.data() + item.size(), t);
      if (ec == std::errc() && end == item.data() + item.size() && t >= 0 && t < 64) types.insert(t);
      else if (!item.empty()) ONLINE_WARN("HOD_R1_TYPES: '{}' is not a game message type (0-63)", item);
      at = comma + 1;
    }
    reltypes::SetTypes(types);
  }
  if (info.force_60fps) info.force_60fps();  // only once online is up: a start that fell back to offline keeps its limit
  ONLINE_LOG("started as {} '{}' (game {}, DLC [{}], OpenHoD {}){}", ModeName(launch.net.mode), vnet::SelfName(),
             info.build, admission.dlc, info.fork_version,
             vnet::JoinString().empty() ? std::string()
             // (without its address and key, but for our tests: privacy.h; the player has the code on the page)
             : launch.from_saved ? ", takes direct joiners" : ", join string " + vnet::JoinString());
}

bool StartRequested() { return R().requested.load(); }

bool StillOnline() {
  auto& r = R();
  if (r.left.load()) return false;
  if (r.starting.load()) return true;
  {
    std::lock_guard lock(r.mu);
    if (!r.failed.empty()) return false;
  }
  return vnet::Started() && vnet::Failure().empty();
}
bool ApiInGroup() { return Enabled(); }
bool ApiIsHost() {
  if (!Enabled()) return false;
  const uint32_t host = RoomHost();  // (in no room: the group's)
  return host && host == vnet::SelfAddress();
}

void NewLaunch() {
  auto& r = R();
  if (!r.requested.load()) return;
  Shutdown();
  gamesock::NewLaunch();
  sessions::NewLaunch();
  hooks::NewLaunch();
  {
    std::lock_guard lock(r.mu);
    r.launch = LaunchOptions{};
    r.steam = r.code = false;
    r.lan_only = false;
    r.outside_port = 0;
    r.failed.clear();
    r.failed_word.clear();
  }
  {
    std::lock_guard lock(g_relayed_mu);
    g_relayed.clear();
  }
  r.starting.store(false);
  r.left.store(false);
  r.requested.store(false);
}

void Shutdown() {
  auto& r = R();
  palsync::Disarm();
  looksync::Disarm();
  unlocks::Disarm();
  chsync::Disarm();
  modmsg::Disarm();
  enemywords::Disarm();
  modsync::Disarm();
  idsync::Disarm();
  pred::Disarm();
  grabsync::Disarm();
  countsync::Disarm();
  chain::Disarm();
  seedwait::Disarm();
  desync::Disarm();
  reltypes::Disarm();
  netframe::Disarm();
  nettap::Disarm();
  if (side::Enabled()) side::Disable();
  ctl::Disable();
  if (vnet::Started()) {
    lobby::Stop();
    if (r.steam)
      steam_session::Stop();
    else if (r.code)
      code_session::Stop();
    else
      vnet::Stop();
    ONLINE_LOG("stopped");
  }
  upnp::Unmap();
  if (r.pipe) {
    pipe::Stop();
    r.pipe = false;
  }
}

}  // namespace online::game
