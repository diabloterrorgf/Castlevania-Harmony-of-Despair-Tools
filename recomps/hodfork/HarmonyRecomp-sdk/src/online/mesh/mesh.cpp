// OpenHoD online (F7): the mesh. Rules in mesh.h; design in docs/research/F7_ONLINE.md (HoD Tools repo).
#include "mesh.h"

#include <algorithm>
#include <bit>
#include <chrono>
#include <cstdlib>
#include <cstring>
#include <deque>
#include <random>
#include <set>
#include <utility>

#include "../../hod/ids/officialdlc.h"
#include "../room/code.h"
#include "clean.h"
#include "wire.h"

static_assert(std::endian::native == std::endian::little, "the mesh wire format assumes a little-endian host");

namespace online::mesh {
namespace {

using link::ConnId;
using link::kNoConn;
using link::Lane;

enum MsgType : uint8_t { kHello = 1, kWelcome = 2, kRefuse = 3, kRoster = 4, kPeerHello = 5, kPeerOk = 6, kApp = 7 };

constexpr size_t kGameHeader = 4;
// Host: a player gone this long leaves the roster and gives its index back (HoD has dropped it long before). One that comes
// back later gets its address and its join count back, but another index.
constexpr uint64_t kForgetGoneMs = 60000;
// A link that comes in can take seconds until its hello is here: Steam looks for a relay, or a line loses packets (direct
// IP says the link is up when it was accepted, before the other side has heard of it). The other player waits
// kJoinAnswerMs for our answer from before its first packet, so the host waits as long for its hello. A direct link
// between two guests has Config::direct_timeout_ms on both ends: the one that dialled gives up then, and the other must
// not take up a link that is given up.
constexpr uint64_t kJoinAnswerMs = 15000;
constexpr uint64_t kPingEveryMs = 500;
// Links that came in and haven't said who they are: past this many the oldest goes (a player's hello follows its link at once).
constexpr size_t kMaxUnknownLinks = 64;
// Refused joiners the host's player is told of: this many in kRefusedWindowMs, the same one once (anybody who finds the port
// can be refused, and a Steam joiner tries again by itself).
constexpr size_t kRefusedShown = 5;
constexpr uint64_t kRefusedWindowMs = 10000;
constexpr size_t kMaxEndpoint = 255, kMaxJoinKey = 64;  // bytes of "ip:port", of a join key
constexpr uint64_t kDirectRetryMs = 10000;
// Host: app messages it forwards that the link would not take yet (its send buffer full: F7.5 ctl messages are up to
// 256 KB) wait here, per receiving link and in order, and go at the next Pump. Past this many bytes in all, new ones
// are dropped (logged as a notice once per Pump); the Mod Loaders' own acks and timeouts handle such a loss.
constexpr size_t kRelayOutMax = 8 * 1024 * 1024;  // a failed or dropped direct link is tried again after this
// A Steam joiner enters the host's lobby, then dials; the host's lobby list may not show it yet. Such a refusal is
// retried every kJoinRetryMs until kJoinRetryForMs after the first one.
constexpr char kNotInLobby[] = "not in the host's Steam lobby";
constexpr char kRoomFull[] = "the room is full";
constexpr char kNotAFriend[] = "the room is for the host's Steam friends";
constexpr uint64_t kJoinRetryMs = 2000;
constexpr uint64_t kJoinRetryForMs = 10000;

uint64_t SteadyMs() {
  return static_cast<uint64_t>(std::chrono::duration_cast<std::chrono::milliseconds>(
                                   std::chrono::steady_clock::now().time_since_epoch())
                                   .count());
}

uint64_t SplitMix(uint64_t x) {
  x += 0x9E3779B97F4A7C15ull;
  x = (x ^ (x >> 30)) * 0xBF58476D1CE4E5B9ull;
  x = (x ^ (x >> 27)) * 0x94D049BB133111EBull;
  return x ^ (x >> 31);
}

uint32_t NextAddress(uint32_t a) {
  uint32_t low = (a + 1) & 0xFFFFFF;
  uint32_t v = 0x0A000000u | low;
  if ((v & 0xFF) == 0 || (v & 0xFF) == 0xFF) return NextAddress(v);
  return v;
}

constexpr char kBase32[] = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567";

std::string AdmissionDiff(const Admission& host, const Admission& joiner) {
  auto diff = [](const char* what, const std::string& h, const std::string& j) {
    return std::string(what) + " differs (host: " + (h.empty() ? "none" : h) + ", you: " + (j.empty() ? "none" : j) +
           ")";
  };
  if (host.build != joiner.build) return diff("game version", host.build, joiner.build);
  if (host.fork != joiner.fork) return diff("OpenHoD version", host.fork, joiner.fork);
  // (the DLC and the game mods: HostHandleHello, which tells both players which)
  return {};
}

}  // namespace

// Kept under 128 bytes: the link's close reason carries it too.
std::string ProtocolRefusal(uint16_t host, uint16_t joiner, bool for_host) {
  const bool host_old = host < joiner;
  const char* who = for_host ? (host_old ? "you need" : "this player needs") : (host_old ? "the host needs" : "you need");
  return std::string(who) + " a newer OpenHoD (online protocol: host " + std::to_string(host) +
         (for_host ? ", joining player " : ", you ") + std::to_string(joiner) + ")";
}

std::string DlcRefusal(const std::string& host_all, const std::string& joiner_all, bool for_host) {
  const std::string host = hod::ids::DlcToMatch(host_all), joiner = hod::ids::DlcToMatch(joiner_all);
  if (host == joiner) return {};
  const std::string joiner_lacks = hod::ids::DlcTitlesMissing(host, joiner), host_lacks = hod::ids::DlcTitlesMissing(joiner, host);
  std::string out;
  const auto add = [&](const std::string& titles, const char* whose) {
    if (!titles.empty()) out += (out.empty() ? ": " : "; ") + std::string(whose) + " lacks " + titles;
  };
  add(joiner_lacks, for_host ? "this player's game" : "your game");
  add(host_lacks, for_host ? "your game" : "the host's game");
  return "the DLC differs" + out;
}

std::string ReadRefusal(const std::string& why) {
  constexpr char kOld[] = "online protocol differs (host ";
  if (why.rfind(kOld, 0) != 0) return why;
  const char* p = why.c_str() + sizeof kOld - 1;
  char* end = nullptr;
  const unsigned long host = std::strtoul(p, &end, 10);
  constexpr char kYou[] = ", you ";
  if (end == p || std::strncmp(end, kYou, sizeof kYou - 1) != 0) return why;
  p = end + sizeof kYou - 1;
  const unsigned long joiner = std::strtoul(p, &end, 10);
  if (end == p || host > 0xFFFF || joiner > 0xFFFF || host == joiner) return why;
  return ProtocolRefusal(static_cast<uint16_t>(host), static_cast<uint16_t>(joiner), false);
}

std::string MakeJoinKey() {
  std::random_device rd;
  std::string key;
  // 16 random bytes = 128 bits, written as 26 base32 characters (5 bits each, last one partial).
  uint8_t bytes[16];
  for (auto& b : bytes) b = static_cast<uint8_t>(rd());
  uint32_t acc = 0;
  int bits = 0;
  for (uint8_t b : bytes) {
    acc = (acc << 8) | b;
    bits += 8;
    while (bits >= 5) {
      key.push_back(kBase32[(acc >> (bits - 5)) & 31]);
      bits -= 5;
    }
  }
  if (bits > 0) key.push_back(kBase32[(acc << (5 - bits)) & 31]);
  return key;
}

bool ParseJoinString(const std::string& s, std::string* address, std::string* key) {
  auto hash = s.rfind('#');
  if (hash == std::string::npos || hash == 0 || hash + 1 >= s.size()) return false;
  if (hash > kMaxEndpoint || s.size() - hash - 1 > kMaxJoinKey) return false;
  *address = s.substr(0, hash);
  if (std::any_of(address->begin(), address->end(), [](unsigned char c) { return c <= ' ' || c >= 0x7F; })) return false;
  *key = s.substr(hash + 1);
  for (char& c : *key) {
    if (c >= 'a' && c <= 'z') c = static_cast<char>(c - 'a' + 'A');
    if (!std::strchr(kBase32, c) || c == 0) return false;
  }
  return address->find(':') != std::string::npos;
}

uint32_t HashAddress(PeerId id) {
  uint32_t v = 0x0A000000u | static_cast<uint32_t>(SplitMix(id) & 0xFFFFFF);
  if ((v & 0xFF) == 0 || (v & 0xFF) == 0xFF) v = NextAddress(v);
  return v;
}

struct Mesh::Impl {
  struct Pending {
    uint64_t since = 0;
    bool outgoing = false;
    uint16_t target = kNoIndex;  // outgoing: whom we dial; incoming: who said hello (waiting for the roster)
    PeerId hello_peer = 0;
    uint32_t hello_joins = 0;  // incoming: the sender's own Member::joins
  };
  struct Delivery {
    bool app = false;
    uint32_t from = 0;
    std::vector<uint8_t> data;
  };

  Callbacks cb;
  link::Link* link = nullptr;
  Config cfg;
  std::string key;
  bool is_host = false;
  bool open = false;  // guests may show the room (Mesh::SetOpen)
  State state = State::kIdle;
  std::string refusal;
  uint16_t self_index = kNoIndex;
  uint32_t self_vaddr = 0;
  ConnId host_conn = kNoConn;
  uint64_t last_ping = 0;

  std::map<uint16_t, Member> members;  // includes self
  std::map<PeerId, uint16_t> index_of_peer;  // host: of the members in the roster
  std::map<PeerId, uint32_t> addr_of_peer;   // host: kept for the whole session
  std::map<PeerId, uint32_t> joins_of_peer;  // host: kept for the whole session
  std::map<uint16_t, uint64_t> gone_since;   // host: members that are not online -> when they left
  uint64_t refused_since = 0;  // the running kRefusedWindowMs
  std::set<std::string> refused_said;  // told in it
  uint16_t next_index = 1;  // host: where the search for a free index starts; it goes round, so one is used again last
  std::map<ConnId, uint16_t> conn_member;  // identified links (host: every member; joiner: direct links)
  std::map<uint16_t, ConnId> member_conn;
  std::map<uint16_t, uint32_t> link_joins;  // joiner: of member_conn's direct links, the Member::joins of the game behind each
  std::map<ConnId, Pending> pending;
  std::map<ConnId, std::deque<std::vector<uint8_t>>> relay_out;  // host: forwarded app messages waiting (above)
  size_t relay_out_bytes = 0;
  bool relay_dropped = false;
  std::map<uint16_t, uint64_t> failed_direct;  // member -> when its last direct link failed; retried after kDirectRetryMs
  uint64_t now = 0;  // the current Pump()'s time

  uint64_t join_started = 0;
  std::string host_address;  // joiner: for a retry after a "not in the lobby yet" refusal
  uint64_t join_retry_at = 0;     // joiner: when to dial the host again (0 = no retry waiting)
  uint64_t join_first_refusal = 0;  // joiner: the first retryable refusal; retries stop kJoinRetryForMs after it
  modmatch::List own_mods;    // cfg.admission.mods, read
  bool host_mods_came = false;  // joiner: refused for its game mods, with the host's list, for Callbacks::on_host_mods
  std::string host_mods;
  std::vector<std::string> refused_joiners;  // host: refusals of joiners, for Callbacks::on_refused
  std::vector<std::pair<std::string, const char*>> put_out;  // host of a code room, for Callbacks::on_put_out

  // Lock order: pump_mu, then mu. pump_mu is held for a whole Pump() and by Leave(), so the link is never shut
  // down while Pump() uses it. Callbacks run with pump_mu held: they must not call Leave().
  std::mutex pump_mu;
  mutable std::mutex mu;
  std::vector<Delivery> deliveries;
  bool roster_changed = false;
  std::vector<std::string> notices;

  // Back to a fresh state, so a later Host()/Join() starts clean. Callbacks and mutexes stay.
  void ResetSession() {
    link = nullptr;
    cfg = Config{};
    key.clear();
    is_host = false;
    open = false;
    state = State::kIdle;
    refusal.clear();
    self_index = kNoIndex;
    self_vaddr = 0;
    host_conn = kNoConn;
    last_ping = 0;
    now = 0;
    join_started = 0;
    host_address.clear();
    join_retry_at = 0;
    join_first_refusal = 0;
    refused_joiners.clear();
    put_out.clear();
    own_mods.clear();
    host_mods_came = false;
    host_mods.clear();
    relay_out.clear();
    relay_out_bytes = 0;
    relay_dropped = false;
    members.clear();
    index_of_peer.clear();
    addr_of_peer.clear();
    joins_of_peer.clear();
    gone_since.clear();
    next_index = 1;
    conn_member.clear();
    member_conn.clear();
    link_joins.clear();
    pending.clear();
    failed_direct.clear();
    deliveries.clear();
    roster_changed = false;
    notices.clear();
  }

  // ---- helpers (mu held) ----
  void SendControl(ConnId c, const wire::Writer& w) { link->Send(c, Lane::kControl, w.data().data(), w.data().size()); }

  // Host: refuses a joiner. `who` = the joiner's name when its hello was read; `here` = the reason as the host's own
  // player reads it (empty: `why`). `host_mods`: the host's list, for modmatch::kDiffer.
  void Refuse(ConnId c, const std::string& why, const std::string& who = std::string(),
              const std::string& here = std::string(), const std::string& host_mods = std::string()) {
    const std::string& shown = here.empty() ? why : here;
    if (now - refused_since >= kRefusedWindowMs) refused_since = now, refused_said.clear();
    std::string text = CleanText(who.empty() ? shown : who + ": " + shown, kMaxReasonChars);
    if (refused_said.size() < kRefusedShown && refused_said.insert(text).second) refused_joiners.push_back(std::move(text));
    wire::Writer w;
    w.U8(kRefuse);
    w.Str(why);
    w.Text(host_mods);
    SendControl(c, w);
    if (const std::string code = CodeEndpoint(c); !code.empty()) put_out.emplace_back(code, room::word::kRefused);
    link->Close(c, 0, why.c_str());
    pending.erase(c);
  }

  std::string ModsText(const modmatch::Diff& d, bool for_host) const {
    return cb.mods_text ? cb.mods_text(d, for_host) : modmatch::English(d, for_host);
  }

  // Joiner: refused for its game mods. `host`: the host's list as it came ("": it has none on); nullptr: only the refusal
  // came, so nobody can say which.
  void RefusedForMods(const std::string* host) {
    modmatch::List theirs;
    modmatch::Diff d;
    if (host && modmatch::Parse(*host, &theirs)) d = modmatch::Compare(theirs, own_mods);
    refusal = CleanText(ModsText(d, false), kMaxReasonChars);
    state = State::kRefused;
    notices.push_back(refusal);
  }

  void DropOldestUnknown() {
    size_t unknown = 0;
    auto oldest = pending.end();
    for (auto it = pending.begin(); it != pending.end(); ++it) {
      if (it->second.outgoing || it->second.hello_peer) continue;
      ++unknown;
      if (oldest == pending.end() || it->second.since < oldest->second.since) oldest = it;
    }
    if (unknown <= kMaxUnknownLinks) return;
    link->Close(oldest->first, 0, "too many links that don't say who they are");
    pending.erase(oldest);
  }

  uint32_t AssignAddress(PeerId id) {
    auto it = addr_of_peer.find(id);
    if (it != addr_of_peer.end()) return it->second;
    std::set<uint32_t> used;
    for (auto& [_, a] : addr_of_peer) used.insert(a);
    used.insert(self_vaddr);
    uint32_t a = HashAddress(id);
    while (used.count(a)) a = NextAddress(a);
    addr_of_peer[id] = a;
    return a;
  }

  void SendRoster(ConnId c, link::Kind to_kind) {
    wire::Writer w;
    w.U8(kRoster);
    w.U8(open ? 1 : 0);
    w.U16(static_cast<uint16_t>(members.size()));
    for (auto& [idx, m] : members) {
      w.U16(idx);
      w.U64(m.peer_id);
      w.U32(m.vaddr);
      w.Str(m.name);
      w.U8(static_cast<uint8_t>(m.kind));
      // An IP member's endpoint goes only to other IP members (F7_ONLINE.md §4, IP privacy), a room number only to those in
      // the code room. (Only one of the two kinds is ever in a game with it; Steam members have none.)
      w.Str(to_kind == m.kind && m.kind != link::Kind::kSteam ? m.endpoint : std::string());
      w.U8(m.online ? 1 : 0);
      w.U32(m.joins);
      w.U8(to_kind == link::Kind::kSteam && m.allows_direct ? 1 : 0);
    }
    SendControl(c, w);
  }

  void BroadcastRoster() {
    for (auto& [idx, c] : member_conn) {
      auto it = members.find(idx);
      if (it != members.end() && it->second.online) SendRoster(c, it->second.kind);
    }
    roster_changed = true;
  }

  // Host: an index no member has; kNoIndex when every one is taken (65,534 players in the roster).
  uint16_t FreeIndex() {
    for (uint32_t tries = 1; tries < kNoIndex; ++tries) {
      const uint16_t idx = next_index;
      next_index = next_index + 1 < kNoIndex ? static_cast<uint16_t>(next_index + 1) : uint16_t{1};
      if (!members.count(idx)) return idx;
    }
    return kNoIndex;
  }

  // Host, each Pump: the players gone for kForgetGoneMs leave the roster.
  void ForgetGone(uint64_t now) {
    bool any = false;
    for (auto it = gone_since.begin(); it != gone_since.end();) {
      if (now < it->second || now - it->second < kForgetGoneMs) {
        ++it;
        continue;
      }
      if (auto m = members.find(it->first); m != members.end()) {
        index_of_peer.erase(m->second.peer_id);
        if (m->second.kind == link::Kind::kCode) put_out.emplace_back(m->second.endpoint, room::word::kReplaced);
        members.erase(m);
        any = true;
      }
      it = gone_since.erase(it);
    }
    if (any) BroadcastRoster();
  }

  // Host: no seat for one more Steam player. Who is in and comes back (a game started again) keeps theirs.
  bool SteamRoomFull(PeerId peer) const {
    if (cfg.steam_seats <= 0) return false;
    int taken = 0;
    for (auto& [idx, m] : members) {
      if (!m.online || m.kind != link::Kind::kSteam) continue;
      if (m.peer_id == peer) return false;
      ++taken;
    }
    return taken >= cfg.steam_seats;
  }

  void HostHandleHello(ConnId c, wire::Reader& r) {
    uint16_t proto = r.U16();
    std::string k = r.Str();
    PeerId peer = r.U64();
    const std::string name = CleanName(r.Str());
    auto kind = static_cast<link::Kind>(r.U8());
    Admission adm;
    adm.build = r.Str();
    adm.dlc = r.Str();
    adm.fork = r.Str();
    adm.modset = r.Str();
    std::string endpoint = r.Str();
    if (!r.ok()) return Refuse(c, "bad hello");
    if (proto != kProtocolVersion) return Refuse(c, ProtocolRefusal(kProtocolVersion, proto, false), name,
                                                 ProtocolRefusal(kProtocolVersion, proto, true));
    // (read after the protocol: a hello of an older one ends before it)
    const std::string mods = r.Text(modmatch::kMaxText);
    const bool has_list = r.ok();
    const bool allows_direct = r.U8() == 1;
    // A Steam connection is authenticated by Steam: its player id must be the SteamID that Steam proved, and the
    // host's lobby check (Steam host) replaces the join key, which never goes into Steam lobby data (§4). An IP
    // connection needs the join key, and never claims the Steam kind.
    if (ConnKind(c) == link::Kind::kSteam) {
      if (kind != link::Kind::kSteam || peer != SteamIdOf(c))
        return Refuse(c, "Steam account and player id differ", name);
      if (cfg.steam_admit && !cfg.steam_admit(peer)) return Refuse(c, kNotInLobby, name);
      if (cfg.steam_welcome && !cfg.steam_welcome(peer)) return Refuse(c, kNotAFriend, name);
      if (SteamRoomFull(peer)) return Refuse(c, kRoomFull, name);
    } else {
      if (kind != ConnKind(c) || (kind == link::Kind::kCode) != (cfg.kind == link::Kind::kCode)) return Refuse(c, "bad hello");
      if (k != key) return Refuse(c, "wrong join key", name);
      // IP players' ids have top byte 0xFE (vnet::LoadOrMakeIpPeerId); a SteamID can't be claimed over IP.
      if ((peer >> 56) != 0xFE) return Refuse(c, "bad player id", name);
    }
    if (peer == 0 || peer == cfg.self_id) return Refuse(c, "bad player id", name);
    if (std::string d = AdmissionDiff(cfg.admission, adm); !d.empty()) return Refuse(c, d, name);
    if (std::string d = DlcRefusal(cfg.admission.dlc, adm.dlc, false); !d.empty())
      return Refuse(c, d, name, DlcRefusal(cfg.admission.dlc, adm.dlc, true));
    // (after the join key: a stranger gets no list)
    modmatch::List theirs;
    if (!has_list || !modmatch::Parse(mods, &theirs)) return Refuse(c, modmatch::kBadList, name);
    if (const modmatch::Diff d = modmatch::Compare(own_mods, theirs); !d.empty())
      return Refuse(c, modmatch::kDiffer, name, ModsText(d, true), cfg.admission.mods);

    uint16_t idx;
    auto known = index_of_peer.find(peer);
    if (known != index_of_peer.end()) {
      idx = known->second;
      // A relaunched player: the new link replaces the stale one (Dojutsu review §5 item 5).
      auto old = member_conn.find(idx);
      if (old != member_conn.end() && old->second != c) {
        ConnId stale = old->second;
        conn_member.erase(stale);
        DropRelay(stale);  // (its close event finds no member any more: drop what waited for it here)
        member_conn.erase(old);
        link->Close(stale, 0, "replaced by a new connection from the same player");
      }
    } else {
      idx = FreeIndex();
      if (idx == kNoIndex) return Refuse(c, "the game is full", name);
      index_of_peer[peer] = idx;
    }
    Member& m = members[idx];
    if (kind == link::Kind::kCode) {
      endpoint = CodeEndpoint(c);  // (its number at the room server, never what it says itself)
      if (!m.endpoint.empty() && m.endpoint != endpoint) put_out.emplace_back(m.endpoint, room::word::kReplaced);
    }
    m.index = idx;
    m.peer_id = peer;
    m.vaddr = AssignAddress(peer);
    m.name = name;
    m.kind = kind;
    m.endpoint = kind != link::Kind::kSteam && endpoint.size() <= kMaxEndpoint ? endpoint : std::string();
    m.online = true;
    m.direct = true;
    m.allows_direct = kind == link::Kind::kSteam && allows_direct;
    m.joins = ++joins_of_peer[peer];
    gone_since.erase(idx);
    pending.erase(c);
    conn_member[c] = idx;
    member_conn[idx] = c;

    wire::Writer w;
    w.U8(kWelcome);
    w.U16(idx);
    w.U32(m.vaddr);
    SendControl(c, w);
    BroadcastRoster();
  }

  // The kind of one connection, from the link's own view of it (a Steam connection's remote is "steam:<id>").
  link::Kind ConnKind(ConnId c) const {
    link::Info info;
    return link->GetInfo(c, &info) ? link::KindOfRemote(info.remote) : link::Kind::kIp;
  }

  // "code:<number>" of a code connection, by the link's own view, else "".
  std::string CodeEndpoint(ConnId c) const {
    link::Info info;
    return link->GetInfo(c, &info) && link::KindOfRemote(info.remote) == link::Kind::kCode ? info.remote : std::string();
  }

  // The SteamID Steam proved for a Steam connection, else 0.
  PeerId SteamIdOf(ConnId c) const {
    link::Info info;
    if (!link->GetInfo(c, &info) || link::KindOfRemote(info.remote) != link::Kind::kSteam) return 0;
    return std::strtoull(info.remote.c_str() + 6, nullptr, 10);
  }

  void JoinerHandleRoster(wire::Reader& r, uint64_t now) {
    const bool now_open = r.U8() == 1;
    uint16_t n = r.U16();
    std::map<uint16_t, Member> fresh;
    for (uint16_t i = 0; i < n && r.ok(); ++i) {
      Member m;
      m.index = r.U16();
      m.peer_id = r.U64();
      m.vaddr = r.U32();
      m.name = CleanName(r.Str());
      m.kind = static_cast<link::Kind>(r.U8());
      m.endpoint = r.Str();
      if (m.endpoint.size() > kMaxEndpoint) m.endpoint.clear();
      m.online = r.U8() != 0;
      m.joins = r.U32();
      m.allows_direct = r.U8() == 1;
      fresh[m.index] = m;
    }
    if (!r.ok()) return;
    open = now_open;
    for (auto& [idx, m] : fresh) {
      auto old = members.find(idx);
      if (old != members.end()) {
        if (m.joins != old->second.joins) DropLinkToOldGame(idx, m.joins);
        m.ping_ms = old->second.ping_ms;
        m.jitter_ms = old->second.jitter_ms;
        m.loss = old->second.loss;
        m.no_ping = old->second.no_ping;
      }
      m.direct = idx == kHostIndex || member_conn.count(idx) > 0;
    }
    // A member the host forgot: what we kept for its index goes too, another player may get it.
    for (auto& [idx, m] : members) {
      if (fresh.count(idx)) continue;
      failed_direct.erase(idx);
      link_joins.erase(idx);
      auto mc = member_conn.find(idx);
      if (mc == member_conn.end()) continue;
      const ConnId gone = mc->second;
      conn_member.erase(gone);
      member_conn.erase(mc);
      link->Close(gone, 0, "the player left the session");
    }
    members = std::move(fresh);
    roster_changed = true;
    // Incoming direct hellos that were waiting for this roster.
    std::vector<ConnId> waiting;
    for (auto& [c, p] : pending)
      if (!p.outgoing && p.hello_peer != 0) waiting.push_back(c);
    for (ConnId c : waiting) TryAcceptPeer(c);
    DialPeers(now);
  }

  // Joiner: the member's game is another one now (a relaunch; the old one may have crashed without closing anything). A direct
  // link to the old one would swallow what we send until it times out: the new one is reached through the host, and by a
  // direct link of its own, which may be here already (its hello can be faster than the host's roster).
  void DropLinkToOldGame(uint16_t idx, uint32_t joins) {
    failed_direct.erase(idx);
    auto mc = member_conn.find(idx);
    if (mc == member_conn.end() || link_joins[idx] >= joins) return;
    const ConnId stale = mc->second;
    conn_member.erase(stale);
    member_conn.erase(mc);
    link->Close(stale, 0, "replaced: the player's game was started again");
  }

  uint32_t OwnJoins() const {
    auto it = members.find(self_index);
    return it == members.end() ? 0 : it->second.joins;
  }

  void DialPeers(uint64_t now) {
    // Direct links: IP to IP members that listen, Steam P2P to Steam members (their peer id is their SteamID), code to code
    // members (each pair has its own way through the relay).
    // A Steam member and an IP member always go through the host (§4, IP privacy).
    if (is_host || self_index == kNoIndex) return;
    for (auto& [idx, m] : members) {
      if (idx == self_index || idx == kHostIndex || idx > self_index) continue;  // the newer member dials
      if (!m.online || m.kind != cfg.kind) continue;
      const std::string address =
          cfg.kind == link::Kind::kSteam ? "steam:" + std::to_string(m.peer_id) + (m.allows_direct ? "+direct" : "") : m.endpoint;
      if (cfg.kind != link::Kind::kSteam && (m.endpoint.empty() || (link::KindOfRemote(m.endpoint) != cfg.kind))) continue;
      if (member_conn.count(idx)) continue;
      if (auto f = failed_direct.find(idx); f != failed_direct.end()) {
        if (now - f->second < kDirectRetryMs) continue;  // through the host for now; try direct again later
        failed_direct.erase(f);
      }
      bool dialing = false;
      for (auto& [c, p] : pending)
        if (p.outgoing && p.target == idx) dialing = true;
      if (dialing) continue;
      std::string err;
      ConnId c = link->Connect(address, &err);
      if (c == kNoConn) {
        failed_direct[idx] = now;
        continue;
      }
      pending[c] = Pending{now, true, idx, 0};
    }
  }

  void SendPeerHello(ConnId c) {
    wire::Writer w;
    w.U8(kPeerHello);
    w.U16(kProtocolVersion);
    w.Str(key);
    w.U16(self_index);
    w.U64(cfg.self_id);
    w.U32(OwnJoins());
    SendControl(c, w);
  }

  // An incoming direct link said who it is; accept it once the roster knows that member.
  void TryAcceptPeer(ConnId c) {
    auto p = pending.find(c);
    if (p == pending.end()) return;
    auto m = members.find(p->second.target);
    // wait for the roster (also for a member it calls gone: only the host lets a player come back)
    if (m == members.end() || !m->second.online || m->second.peer_id != p->second.hello_peer) return;
    if (m->second.kind == link::Kind::kCode && m->second.endpoint != CodeEndpoint(c)) return;  // (another member with its name)
    uint16_t idx = p->second.target;
    link_joins[idx] = p->second.hello_joins;
    if (auto old = member_conn.find(idx); old != member_conn.end() && old->second != c) {
      conn_member.erase(old->second);
      DropRelay(old->second);
      link->Close(old->second, 0, "replaced");
    }
    pending.erase(p);
    conn_member[c] = idx;
    member_conn[idx] = c;
    m->second.direct = true;
    wire::Writer w;
    w.U8(kPeerOk);
    w.U16(self_index);
    w.U32(OwnJoins());
    SendControl(c, w);
    roster_changed = true;
  }

  void HandleControl(ConnId c, const std::vector<uint8_t>& data, uint64_t now) {
    if (data.empty()) return;
    wire::Reader r(data.data() + 1, data.size() - 1);
    const uint8_t type = data[0];
    const bool from_host = !is_host && c == host_conn;
    const bool identified = conn_member.count(c) > 0;

    switch (type) {
      case kHello:
        if (is_host && pending.count(c)) HostHandleHello(c, r);
        break;
      case kWelcome:
        if (from_host) {
          const uint16_t index = r.U16();
          const uint32_t vaddr = r.U32();
          if (r.ok()) {
            self_index = index;
            self_vaddr = vaddr;
            state = State::kInSession;
            roster_changed = true;
          }
        }
        break;
      case kRefuse:
        if (from_host) {
          std::string why = ReadRefusal(r.Str());
          if (why == modmatch::kDiffer) {
            host_mods = r.Text(modmatch::kMaxText);
            if (!r.ok()) host_mods.clear();
            host_mods_came = r.ok();
            RefusedForMods(host_mods_came ? &host_mods : nullptr);
            break;
          }
          if (state == State::kJoining && ScheduleJoinRetry(why, now)) break;
          refusal = CleanText(why, kMaxReasonChars);
          state = State::kRefused;
          notices.push_back("The host refused the join: " + refusal);
        }
        break;
      case kRoster:
        if (from_host) JoinerHandleRoster(r, now);
        break;
      case kPeerHello: {
        if (is_host || !pending.count(c) || pending[c].outgoing) break;
        uint16_t proto = r.U16();
        std::string k = r.Str();
        uint16_t idx = r.U16();
        PeerId peer = r.U64();
        const uint32_t joins = r.U32();
        // Steam: Steam proved the sender's SteamID, which must be the peer id it claims. IP: the join key.
        const bool steam_conn = ConnKind(c) == link::Kind::kSteam;
        const bool who_ok = steam_conn ? cfg.kind == link::Kind::kSteam && peer == SteamIdOf(c)
                                       : k == key && (peer >> 56) == 0xFE && ConnKind(c) == cfg.kind;
        if (!r.ok() || proto != kProtocolVersion || !who_ok || idx == kHostIndex || idx == self_index) {
          link->Close(c, 0, "bad peer hello");
          pending.erase(c);
          break;
        }
        pending[c].target = idx;
        pending[c].hello_peer = peer;
        pending[c].hello_joins = joins;
        TryAcceptPeer(c);
        break;
      }
      case kPeerOk: {
        auto p = pending.find(c);
        if (p == pending.end() || !p->second.outgoing) break;
        uint16_t idx = r.U16();
        const uint32_t joins = r.U32();
        if (!r.ok() || idx != p->second.target) break;
        link_joins[idx] = joins;
        pending.erase(p);
        conn_member[c] = idx;
        member_conn[idx] = c;
        if (auto m = members.find(idx); m != members.end()) m->second.direct = true;
        roster_changed = true;
        break;
      }
      case kApp: {
        uint16_t from = r.U16();
        uint16_t to = r.U16();
        if (!r.ok()) break;
        RouteIncoming(c, from, to, r.rest(), r.left(), /*app=*/true, from_host, identified);
        break;
      }
      default:
        break;
    }
  }

  // Host: forwards an app message on the reliable lane, after any that wait for the same link (order per link).
  void ForwardApp(ConnId out, const std::vector<uint8_t>& msg) {
    auto& q = relay_out[out];
    if (q.empty() && link->Send(out, Lane::kControl, msg.data(), msg.size())) {
      relay_out.erase(out);
      return;
    }
    if (relay_out_bytes + msg.size() > kRelayOutMax) {
      if (q.empty()) relay_out.erase(out);
      relay_dropped = true;
      return;
    }
    q.push_back(msg);
    relay_out_bytes += msg.size();
  }

  // Host, each Pump: the forwarded app messages that waited, in order, until the link refuses one again.
  void FlushRelay() {
    for (auto it = relay_out.begin(); it != relay_out.end();) {
      auto& q = it->second;
      while (!q.empty() && link->Send(it->first, Lane::kControl, q.front().data(), q.front().size())) {
        relay_out_bytes -= q.front().size();
        q.pop_front();
      }
      it = q.empty() ? relay_out.erase(it) : std::next(it);
    }
  }

  // A link is gone: what waited for it goes too.
  void DropRelay(ConnId c) {
    auto it = relay_out.find(c);
    if (it == relay_out.end()) return;
    for (auto& m : it->second) relay_out_bytes -= m.size();
    relay_out.erase(it);
  }

  // A game datagram or app message arrived on `c`: forward it (host) or deliver it.
  void RouteIncoming(ConnId c, uint16_t from, uint16_t to, const uint8_t* p, size_t n, bool app, bool from_host,
                     bool identified) {
    if (!from_host) {
      // A direct link (or a joiner's link at the host) may only speak for its own member.
      auto it = conn_member.find(c);
      if (!identified || it == conn_member.end() || it->second != from) return;
    }
    if (to != self_index) {
      if (!is_host) return;
      auto out = member_conn.find(to);
      if (out == member_conn.end()) return;
      if (app) {
        wire::Writer w;
        w.U8(kApp);
        w.U16(from);
        w.U16(to);
        w.Bytes(p, n);
        ForwardApp(out->second, w.data());
      } else {
        wire::Writer w;
        w.U16(from);
        w.U16(to);
        w.Bytes(p, n);
        link->Send(out->second, Lane::kGame, w.data().data(), w.data().size());
      }
      return;
    }
    auto m = members.find(from);
    if (m == members.end()) return;
    deliveries.push_back(Delivery{app, m->second.vaddr, std::vector<uint8_t>(p, p + n)});
  }

  // Joiner: a "not in the host's Steam lobby" refusal while the host's lobby list catches up. True = a dial again
  // is waiting (the state stays kJoining); false = give up.
  bool ScheduleJoinRetry(const std::string& why, uint64_t now) {
    if (why != kNotInLobby || host_address.empty()) return false;
    if (join_retry_at != 0) return true;  // already waiting (the refusal and the close both say it)
    if (join_first_refusal == 0) {
      join_first_refusal = now ? now : 1;
      notices.push_back("The host's Steam lobby does not list you yet; trying again.");
    }
    if (now - join_first_refusal >= kJoinRetryForMs) return false;
    join_retry_at = now + kJoinRetryMs;
    return true;
  }

  // Joiner: dial the host again once a retry's wait is over.
  void JoinRetry(uint64_t now) {
    if (state != State::kJoining || join_retry_at == 0 || now < join_retry_at) return;
    join_retry_at = 0;
    if (host_conn != kNoConn) link->Close(host_conn, 0, "retrying the join");  // its close is no longer ours
    std::string err;
    host_conn = link->Connect(host_address, &err);
    if (host_conn == kNoConn) {
      if (now - join_first_refusal < kJoinRetryForMs) {  // still inside the retry window: try again later
        join_retry_at = now + kJoinRetryMs;
        return;
      }
      refusal = err.empty() ? "could not reach the host" : err;
      state = State::kRefused;
      notices.push_back("Could not join: " + refusal);
      return;
    }
    join_started = now;
  }

  void HandleClosed(ConnId c, const std::string& why) {
    if (auto p = pending.find(c); p != pending.end()) {
      if (p->second.outgoing) failed_direct[p->second.target] = now;  // a dial that failed: use the relay
      pending.erase(p);
    }
    if (!is_host && c == host_conn) {
      host_conn = kNoConn;
      if (state == State::kJoining && (join_retry_at != 0 || ScheduleJoinRetry(why, now))) return;
      if (state == State::kJoining) {
        // The host closes with its refusal text as the reason, in case the refusal message itself was lost.
        if (refusal.empty() && why == modmatch::kDiffer) {
          RefusedForMods(nullptr);
        } else if (refusal.empty()) {
          refusal = why.empty() ? "could not reach the host" : CleanText(ReadRefusal(why), kMaxReasonChars);
          notices.push_back("Could not join: " + refusal);
        }
        state = State::kRefused;
      } else if (state == State::kInSession) {
        refusal = "the link to the host was lost";
        state = State::kLost;
        notices.push_back("Lost the link to the host.");
      }
      return;
    }
    auto it = conn_member.find(c);
    if (it == conn_member.end()) return;
    uint16_t idx = it->second;
    conn_member.erase(it);
    DropRelay(c);
    if (auto mc = member_conn.find(idx); mc != member_conn.end() && mc->second == c) member_conn.erase(mc);
    if (is_host) {
      if (auto m = members.find(idx); m != members.end()) {
        m->second.online = false;  // kept in the roster for a while (ForgetGone): HoD decides when a player is gone
        gone_since[idx] = now;
        m->second.direct = false;
      }
      BroadcastRoster();
    } else {
      if (auto m = members.find(idx); m != members.end()) m->second.direct = false;
      failed_direct[idx] = now;  // through the host until a later retry links directly again
      roster_changed = true;
    }
  }

  ConnId Route(uint16_t idx) const {
    auto it = member_conn.find(idx);
    if (it != member_conn.end()) return it->second;
    if (!is_host && host_conn != kNoConn && state == State::kInSession) return host_conn;
    return kNoConn;
  }

  uint16_t IndexOf(uint32_t vaddr) const {
    for (auto& [idx, m] : members)
      if (m.vaddr == vaddr) return idx;
    return kNoIndex;
  }
};

Mesh::Mesh(Callbacks callbacks) : impl_(std::make_unique<Impl>()) { impl_->cb = std::move(callbacks); }

Mesh::~Mesh() { Leave(); }

bool Mesh::Host(link::Link* link, const Config& config, const std::string& key, std::string* error) {
  std::lock_guard pump_lock(impl_->pump_mu);  // the link is set up while no Pump() uses it
  std::lock_guard lock(impl_->mu);
  auto& s = *impl_;
  if (s.state != State::kIdle) {
    if (error) *error = "already online";
    return false;
  }
  modmatch::List own_mods;
  if (!modmatch::Parse(config.admission.mods, &own_mods)) {
    if (error) *error = "the list of this PC's game mods could not be read: start the game again from HoD Tools (Mod Loader)";
    return false;
  }
  s.own_mods = std::move(own_mods);
  s.link = link;
  s.cfg = config;
  s.key = key;
  s.is_host = true;
  if (!link->Listen(config.listen_port, error)) return false;
  s.self_index = kHostIndex;
  s.self_vaddr = HashAddress(config.self_id);
  s.addr_of_peer[config.self_id] = s.self_vaddr;
  s.index_of_peer[config.self_id] = kHostIndex;
  Member self;
  self.index = kHostIndex;
  self.peer_id = config.self_id;
  self.vaddr = s.self_vaddr;
  self.name = CleanName(config.name);
  self.kind = config.kind;
  self.online = true;
  self.direct = true;
  self.allows_direct = config.allows_direct;
  s.members[kHostIndex] = self;
  s.state = State::kInSession;
  s.roster_changed = true;
  return true;
}

bool Mesh::Join(link::Link* link, const Config& config, const std::string& host_address, const std::string& key,
                std::string* error) {
  std::lock_guard pump_lock(impl_->pump_mu);
  std::lock_guard lock(impl_->mu);
  auto& s = *impl_;
  if (s.state != State::kIdle) {
    if (error) *error = "already online";
    return false;
  }
  modmatch::List own_mods;
  if (!modmatch::Parse(config.admission.mods, &own_mods)) {
    if (error) *error = "the list of this PC's game mods could not be read: start the game again from HoD Tools (Mod Loader)";
    return false;
  }
  s.own_mods = std::move(own_mods);
  s.link = link;
  s.cfg = config;
  s.key = key;
  s.is_host = false;
  // A joiner listens for the direct links of newer members: IP on its own port (0 = not at all), Steam on P2P.
  // An IP port that is taken (an old game that still hangs) only costs the direct links: the hello then names no endpoint,
  // and the others reach us through the host.
  if (std::string why; config.kind == link::Kind::kIp && config.listen_port != 0 && !link->Listen(config.listen_port, &why))
    s.notices.push_back("Other players reach you through the host: " + why);
  if (config.kind != link::Kind::kIp && !link->Listen(0, error)) return false;
  s.host_conn = link->Connect(host_address, error);
  if (s.host_conn == kNoConn) return false;
  s.state = State::kJoining;
  s.host_address = host_address;
  return true;
}

void Mesh::Leave() {
  std::lock_guard pump_lock(impl_->pump_mu);
  std::lock_guard lock(impl_->mu);
  auto& s = *impl_;
  if (!s.link) return;
  s.link->Shutdown();
  s.ResetSession();
}

void Mesh::Pump(uint64_t now_ms) {
  if (now_ms == 0) now_ms = SteadyMs();
  std::lock_guard pump_lock(impl_->pump_mu);
  std::vector<link::Event> events;
  std::vector<link::Message> messages;
  link::Link* link;
  {
    std::lock_guard lock(impl_->mu);
    link = impl_->link;
  }
  if (!link) return;
  link->Poll(&events, &messages);

  std::vector<Impl::Delivery> deliveries;
  bool roster_changed;
  std::vector<std::string> notices;
  std::vector<std::string> refused;
  std::vector<std::pair<std::string, const char*>> put_out;
  bool host_mods_came = false;
  std::string host_mods;
  {
    std::lock_guard lock(impl_->mu);
    auto& s = *impl_;
    s.now = now_ms;
    if (s.is_host) s.FlushRelay();
    for (auto& e : events) {
      switch (e.type) {
        case link::Event::Type::kIncoming:
          s.pending[e.conn] = Impl::Pending{now_ms, false, kNoIndex, 0};
          s.DropOldestUnknown();
          break;
        case link::Event::Type::kConnected:
          if (link::Info info; s.link->GetInfo(e.conn, &info) && !info.encrypted) {
            // Never play over an unencrypted link (F7_ONLINE.md §5).
            s.link->Close(e.conn, 0, "link is not encrypted");
            break;
          }
          if (!s.is_host && e.conn == s.host_conn) {
            wire::Writer w;
            w.U8(kHello);
            w.U16(kProtocolVersion);
            w.Str(s.key);
            w.U64(s.cfg.self_id);
            w.Str(s.cfg.name);
            w.U8(static_cast<uint8_t>(s.cfg.kind));
            w.Str(s.cfg.admission.build);
            w.Str(s.cfg.admission.dlc);
            w.Str(s.cfg.admission.fork);
            w.Str(s.cfg.admission.modset);
            const bool listening = s.cfg.kind == link::Kind::kIp && s.cfg.reachable &&
                                   !s.cfg.advertised_host.empty() && link->ListenPort() != 0;
            const uint16_t port = s.cfg.advertised_port ? s.cfg.advertised_port : link->ListenPort();
            w.Str(listening ? s.cfg.advertised_host + ":" + std::to_string(port) : std::string());
            w.Text(s.cfg.admission.mods);
            w.U8(s.cfg.allows_direct ? 1 : 0);
            s.SendControl(e.conn, w);
          } else if (auto p = s.pending.find(e.conn); p != s.pending.end()) {
            if (p->second.outgoing) s.SendPeerHello(e.conn);
          }
          break;
        case link::Event::Type::kClosed:
          break;  // after the messages: a refusal sent just before a close must be read first
      }
    }
    for (auto& m : messages) {
      if (m.lane == Lane::kControl) {
        s.HandleControl(m.conn, m.data, now_ms);
      } else if (m.data.size() >= kGameHeader) {
        wire::Reader r(m.data.data(), m.data.size());
        uint16_t from = r.U16();
        uint16_t to = r.U16();
        s.RouteIncoming(m.conn, from, to, r.rest(), r.left(), false, !s.is_host && m.conn == s.host_conn,
                        s.conn_member.count(m.conn) > 0);
      }
    }
    for (auto& e : events)
      if (e.type == link::Event::Type::kClosed) s.HandleClosed(e.conn, e.description);
    s.JoinRetry(now_ms);
    if (s.is_host) s.ForgetGone(now_ms);
    if (s.state == State::kJoining && !s.join_started) s.join_started = now_ms;   // (the clock Pump runs on)
    // A host that accepts but never answers (not while a retry waits: there is no link to the host then).
    if (s.state == State::kJoining && s.join_retry_at == 0 && s.join_started && now_ms > s.join_started &&
        now_ms - s.join_started > kJoinAnswerMs) {
      s.refusal = "the host did not answer";
      s.state = State::kRefused;
      s.notices.push_back("Could not join: the host did not answer");
      if (s.host_conn != kNoConn) s.link->Close(s.host_conn, 0, "no answer");
      s.host_conn = kNoConn;
    }
    // Direct attempts and unidentified links that took too long.
    std::vector<ConnId> stale;
    for (auto& [c, p] : s.pending)
      if (now_ms - p.since > (s.is_host ? kJoinAnswerMs : static_cast<uint64_t>(s.cfg.direct_timeout_ms)))
        stale.push_back(c);
    for (ConnId c : stale) {
      auto p = s.pending[c];
      s.pending.erase(c);
      if (p.outgoing) s.failed_direct[p.target] = now_ms;
      s.link->Close(c, 0, "no hello in time");
    }
    if (s.state == State::kInSession) s.DialPeers(now_ms);  // retries direct links whose wait is over
    if (now_ms - s.last_ping >= kPingEveryMs) {
      s.last_ping = now_ms;
      for (auto& [idx, m] : s.members) {
        if (idx == s.self_index) continue;
        ConnId c = s.Route(idx);
        link::Info info;
        const bool have = c != kNoConn && s.link->GetInfo(c, &info);
        const int ping = have ? info.ping_ms : -1;
        // One sample without a ping, of a link that has just closed: the next one is of the route that takes its place.
        if (ping < 0 && m.ping_ms >= 0 && m.online && !m.no_ping) {
          m.no_ping = true;
          continue;
        }
        m.no_ping = false;
        if (ping >= 0 && m.ping_ms >= 0) {  // R1 H4: jitter from successive ping samples
          const float d = static_cast<float>(ping > m.ping_ms ? ping - m.ping_ms : m.ping_ms - ping);
          m.jitter_ms = m.jitter_ms < 0.f ? d : m.jitter_ms + (d - m.jitter_ms) / 8.f;
        } else if (ping < 0) {
          m.jitter_ms = -1.f;
        }
        m.ping_ms = ping;
        m.loss = have && info.quality >= 0.f ? 1.f - info.quality : -1.f;
      }
    }
    deliveries.swap(s.deliveries);
    roster_changed = s.roster_changed;
    s.roster_changed = false;
    if (s.relay_dropped) {
      s.relay_dropped = false;
      s.notices.push_back("Dropped a relayed control message: too much waiting for slow links");
    }
    notices.swap(s.notices);
    refused.swap(s.refused_joiners);
    put_out.swap(s.put_out);
    host_mods_came = std::exchange(s.host_mods_came, false);
    if (host_mods_came) host_mods.swap(s.host_mods);
  }
  // Callbacks without the lock: they may send.
  for (auto& d : deliveries) {
    auto& fn = d.app ? impl_->cb.on_app : impl_->cb.on_game;
    if (fn) fn(d.from, d.data.data(), d.data.size());
  }
  if (roster_changed && impl_->cb.on_roster) impl_->cb.on_roster();
  if (impl_->cb.on_notice)
    for (auto& n : notices) impl_->cb.on_notice(n);
  if (impl_->cb.on_refused)
    for (auto& r : refused) impl_->cb.on_refused(r);
  if (impl_->cb.on_put_out)
    for (auto& [who, why] : put_out) impl_->cb.on_put_out(who, why);
  if (host_mods_came && impl_->cb.on_host_mods) impl_->cb.on_host_mods(host_mods);
}

bool Mesh::DropDirect(uint32_t vaddr) {
  std::lock_guard lock(impl_->mu);
  auto& s = *impl_;
  if (!s.link || s.is_host) return false;
  uint16_t idx = s.IndexOf(vaddr);
  auto mc = s.member_conn.find(idx);
  if (idx == kNoIndex || mc == s.member_conn.end()) return false;
  ConnId c = mc->second;
  s.member_conn.erase(mc);
  s.conn_member.erase(c);
  if (auto m = s.members.find(idx); m != s.members.end()) m->second.direct = false;
  s.failed_direct[idx] = s.now;
  s.roster_changed = true;
  s.link->Close(c, 0, "dropped (debug fault)");
  return true;
}

bool Mesh::SendGame(uint32_t to_vaddr, const void* data, size_t size) {
  std::lock_guard lock(impl_->mu);
  auto& s = *impl_;
  if (!s.link || s.state != State::kInSession) return false;
  uint16_t to = s.IndexOf(to_vaddr);
  if (to == kNoIndex || to == s.self_index) return false;
  ConnId c = s.Route(to);
  if (c == kNoConn) return false;
  wire::Writer w;
  w.U16(s.self_index);
  w.U16(to);
  w.Bytes(data, size);
  return s.link->Send(c, Lane::kGame, w.data().data(), w.data().size());
}

bool Mesh::SendApp(uint32_t to_vaddr, const void* data, size_t size) {
  std::lock_guard lock(impl_->mu);
  auto& s = *impl_;
  if (!s.link || s.state != State::kInSession) return false;
  uint16_t to = s.IndexOf(to_vaddr);
  if (to == kNoIndex || to == s.self_index) return false;
  ConnId c = s.Route(to);
  if (c == kNoConn) return false;
  wire::Writer w;
  w.U8(kApp);
  w.U16(s.self_index);
  w.U16(to);
  w.Bytes(data, size);
  return s.link->Send(c, Lane::kControl, w.data().data(), w.data().size());
}

State Mesh::state() const {
  std::lock_guard lock(impl_->mu);
  return impl_->state;
}
std::string Mesh::refusal() const {
  std::lock_guard lock(impl_->mu);
  return impl_->refusal;
}
bool Mesh::IsHost() const {
  std::lock_guard lock(impl_->mu);
  return impl_->is_host;
}
std::vector<std::string> Mesh::ModTitles() const {
  std::lock_guard lock(impl_->mu);
  return modmatch::Compare(impl_->own_mods, {}).missing;  // (what somebody without a mod would be told)
}
void Mesh::SetOpen(bool open) {
  std::lock_guard lock(impl_->mu);
  auto& s = *impl_;
  if (!s.is_host || s.open == open) return;
  s.open = open;
  s.BroadcastRoster();
}
bool Mesh::Open() const {
  std::lock_guard lock(impl_->mu);
  return impl_->open;
}
uint32_t Mesh::SelfAddress() const {
  std::lock_guard lock(impl_->mu);
  return impl_->self_vaddr;
}
uint16_t Mesh::SelfIndex() const {
  std::lock_guard lock(impl_->mu);
  return impl_->self_index;
}
std::vector<Member> Mesh::Members() const {
  std::lock_guard lock(impl_->mu);
  std::vector<Member> out;
  for (auto& [_, m] : impl_->members) out.push_back(m);
  return out;
}
bool Mesh::FindByAddress(uint32_t vaddr, Member* out) const {
  std::lock_guard lock(impl_->mu);
  uint16_t idx = impl_->IndexOf(vaddr);
  if (idx == kNoIndex) return false;
  *out = impl_->members.at(idx);
  return true;
}
link::ConnId Mesh::RouteConn(uint32_t vaddr) const {
  std::lock_guard lock(impl_->mu);
  uint16_t idx = impl_->IndexOf(vaddr);
  return idx == kNoIndex ? kNoConn : impl_->Route(idx);
}

}  // namespace online::mesh
