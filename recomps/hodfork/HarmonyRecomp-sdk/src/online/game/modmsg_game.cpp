// OpenHoD online: what a script mod sends to the other PCs, the game side (modmsg.h). The behaviour engine (bh_host.cpp) sends
// and takes; the parts go on the side channel's reliable lane; which mod a tag is comes from modsync's tables.

#include "modmsg_game.h"

#include <algorithm>
#include <atomic>
#include <chrono>
#include <deque>
#include <map>
#include <mutex>
#include <utility>

#include "game.h"
#include "members.h"
#include "modsync_game.h"
#include "side.h"
#include "vnet.h"
#include "xnet.h"

namespace online::game::modmsg {
namespace {

struct Came {
  uint64_t played = 0;  // State::played when it came
  Message m;
  size_t Bytes() const { return m.value.size() + sizeof(Came); }
};
// What one mod sends to a member.
struct OutLane {
  Outbox box;
  // Does the member keep up? (SendAll)
  bool behind = false;   // at the last look: it has no room, another member has
  uint64_t looked = 0;   // when that was
  uint64_t paid = 0;     // Member::acked then
  uint64_t acked = 0;    // bytes of this mod it has acknowledged in all
  uint64_t own_paid = 0;  // the same, at the last look
  uint64_t owed = 0;     // bytes: kSlowRate for each ms it was behind, less what it has acknowledged
  uint64_t own = 0;      // the part of that which only bytes of this mod pay
  bool skipped = false;  // it misses messages until it has room again
  bool held = false;     // its PC asked for no more (kHold)
  uint64_t asked = 0;    // when it said so, or was asked last whether it is still so
  std::deque<std::pair<uint64_t, uint32_t>> flight;  // the parts on the way: their numbers (State::parts) and bytes
  uint64_t turn = 0;     // its next part's place in the link's order (SendLocked)
};
// What comes from the same mod of a member.
struct InLane {
  Inbox box;
  uint16_t local = 0;                                  // our number of the mod
  std::map<uint32_t, std::pair<Kept, size_t>> values;  // by their numbers, with their sizes
  std::deque<uint32_t> order;                          // the numbers, oldest first
  size_t value_bytes = 0;
  std::deque<Came> came;                               // messages, oldest first
  size_t came_bytes = 0;
  bool told = false;                                   // the member was asked for no more
  uint64_t told_ms = 0;
};
std::atomic<uint64_t> g_lives{0};
struct Member {
  std::map<uint16_t, OutLane> out;  // by our number of the mod
  std::map<uint16_t, InLane> in;    // by its number of the mod; only of mods that are here, one for each (Lane)
  uint64_t life = ++g_lives;        // another one when it left and came back
  uint64_t heard = 0;               // when it last acknowledged anything, or when the first of what is on the way went
  uint64_t acked = 0;               // bytes it has acknowledged in all
  uint64_t seen = 0;                // the newest part it has acknowledged (OutLane::flight)
  size_t came_bytes = 0;            // of all its mods
  bool waits = false;               // its player isn't in the stage yet (until the next Tick)
  bool absent = false;              // ... and wasn't for kWaitMs of play (said once a stage)
  uint16_t turn = 0;                // the mod Next asked last
  uint32_t route = 0;               // the link it was last reached over

  uint32_t OnTheWay() const {
    uint32_t n = 0;
    for (const auto& [tag, l] : out) n += l.box.OnTheWay();
    return n;
  }
  void Acked(OutLane& l, uint32_t bytes, uint64_t now) {
    acked += std::min(bytes, l.box.OnTheWay()), l.acked += std::min(bytes, l.box.OnTheWay());
    l.box.Acked(bytes, now);
    heard = now;
    while (bytes && !l.flight.empty()) {
      const uint32_t n = std::min(bytes, l.flight.front().second);
      bytes -= n;
      if (l.flight.front().second -= n) break;
      seen = std::max(seen, l.flight.front().first);
      l.flight.pop_front();
    }
  }
  // The lane of its mod `tag`, `local` here. A mod of ours has one: a member that numbers its mods anew loses what came under the
  // old number, else a changed one could have a lane made for every number there is.
  InLane& Lane(uint16_t tag, uint16_t local) {
    const auto [it, made] = in.try_emplace(tag);
    if (made || it->second.local != local) {
      it->second.local = local;
      for (auto k = in.begin(); k != in.end();) {
        if (k->first == tag || k->second.local != local) {
          ++k;
          continue;
        }
        came_bytes -= k->second.came_bytes;
        k = in.erase(k);
      }
    }
    return it->second;
  }
  // The number names this value only, whichever mod had it before. Past the limits the oldest of the mod with most of them go.
  void Keep(uint16_t tag, uint32_t number, Kept value, size_t size) {
    for (auto& [t, l] : in)
      if (l.values.count(number)) DropValue(l, std::find(l.order.begin(), l.order.end(), number));
    InLane& mine = in[tag];
    mine.value_bytes += size;
    mine.values[number] = {std::move(value), size};
    mine.order.push_back(number);
    for (;;) {
      size_t count = 0, bytes = 0;
      for (const auto& [t, l] : in) count += l.order.size(), bytes += l.value_bytes;
      if (count <= kKeptValues && bytes <= kKeptBytes) return;
      InLane* most = nullptr;
      for (auto& [t, l] : in) {
        if (l.order.empty() || l.order.front() == number) continue;
        if (!most || (bytes > kKeptBytes ? l.value_bytes > most->value_bytes : l.order.size() > most->order.size())) most = &l;
      }
      if (!most) return;
      DropValue(*most, most->order.begin());
    }
  }
  static void DropValue(InLane& l, std::deque<uint32_t>::iterator at) {
    const auto v = l.values.find(*at);
    l.value_bytes -= v->second.second;
    l.values.erase(v);
    l.order.erase(at);
  }
  Came Pop(InLane& l) {
    Came c = std::move(l.came.front());
    l.came.pop_front();
    l.came_bytes -= c.Bytes(), came_bytes -= c.Bytes();
    return c;
  }
  void Put(InLane& l, Came c, bool front) {
    l.came_bytes += c.Bytes(), came_bytes += c.Bytes();
    if (front) l.came.push_front(std::move(c));
    else l.came.push_back(std::move(c));
  }
  bool Full(const InLane& l) const {
    return l.came_bytes > kWaitingBytes || (came_bytes > kAllWaitingBytes && l.came_bytes > kFewBytes);
  }
};
struct State {
  std::atomic<bool> armed{false};
  std::atomic<Kept (*)(const std::vector<uint8_t>&)> read{nullptr};
  std::mutex mu;  // guards below; held while parts go out, so that they keep their order
  std::map<uint32_t, Member> by;
  uint32_t first = 0;      // which of several with the same place goes first the next time
  uint64_t parts = 0;      // that went, to anyone
  std::map<uint16_t, uint32_t> back;  // of each of our mods (Back)
  std::map<uint32_t, uint64_t> link_turn;  // of each link: the place of the part that went last
  uint32_t turn = 0;       // the member Next asked last
  uint32_t stage = 0;      // this PC's, by its seed; 0: none
  std::deque<uint32_t> over;  // the last ones it has left: a message for one of these comes too late. For any other it may be early
  uint64_t played = 0;     // ms of play, in all stages
  uint64_t ticked = 0;     // the last Tick
  uint64_t refreshed = 0;  // the last look at who is in the session
  uint64_t in = 0, out = 0, values_in = 0, bad = 0, behind = 0, missed = 0, late = 0;
};
State& S() {
  static State* s = new State();  // never destroyed: the pump or a game thread may still call in at exit
  return *s;
}

uint64_t (*g_clock)() = nullptr;  // (tests)
uint64_t NowMs() {
  if (g_clock) return g_clock();
  return static_cast<uint64_t>(
      std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::steady_clock::now().time_since_epoch()).count());
}

bool SendTo(uint32_t vaddr, uint16_t tag, std::vector<uint8_t> packet) {
  packet.insert(packet.begin(), {static_cast<uint8_t>(tag >> 8), static_cast<uint8_t>(tag)});
  return side::SendKind(kKind, vaddr, packet.data(), packet.size(), side::Lane::kReliable);
}

// The parts that may go now. The mods of every member share a link by bytes: each part's place in the order is where the last one of
// the same mod to the same member ended, or where the link is now if that is later. So a mod that sends little goes before
// those that send much, and nobody waits for ever: whose turn it is and who finds too little room is waited for. Members who share a
// link (all who are reached over the host) share its window too, each at most an equal part of it, also while the others
// need none: else one who is slow or never answers could fill the window, and nobody would get anything. A member that has been
// silent for kStuckMs doesn't count.
constexpr size_t kSmallPart = 1024;  // (larger ones leave room for one part, so that a small one needn't wait for an acknowledgment)
void SendLocked() {
  const uint64_t now = NowMs();
  struct Link {
    uint32_t used = 0, members = 0;
    uint64_t* turn = nullptr;
    bool full = false;
  };
  struct Way {  // to one member
    uint32_t vaddr;
    Member* m;
    Link* link;
    uint32_t used;
    size_t open = 0;  // (kMostOpen)
    bool full = false;
  };
  struct Turn {
    uint16_t tag;
    OutLane* lane;
    Way* way;
    bool not_now = false;
    uint64_t Place() const { return std::max(lane->turn, *way->link->turn); }
  };
  std::map<uint32_t, Link> links;
  std::deque<Way> ways;
  std::vector<Turn> turns;
  for (auto& [v, m] : S().by) {
    Way* way = nullptr;
    const uint32_t route = vnet::RouteOf(v);
    ++links[route].members;
    for (auto& [tag, l] : m.out) {
      if (l.box.Lost(now)) {
        ONLINE_LOG("mods: nothing heard from {} about our messages for {} s: they are given up", IpText(v), kLostMs / 1000);
        l.flight.clear();
        SendTo(v, tag, {kGone});
      }
      if (l.box.Room() && std::exchange(l.skipped, false)) ++S().back[tag];
      if (l.box.Room() && !l.box.OnTheWay()) continue;
      if (!way) {
        way = &ways.emplace_back(Way{v, &m, &links[route], 0});
        way->link->turn = &S().link_turn[route];
        if (std::exchange(m.route, route) != route)
          for (auto& [t, x] : m.out) x.turn = 0;  // (the places are those of one link)
      }
      way->used += l.box.OnTheWay(), way->open += l.box.Open();
      if (l.box.Room()) continue;
      if (!l.held) turns.push_back({tag, &l, way});
      else if (Past(now, l.asked, kAskMs) && SendTo(v, tag, {kAsk})) l.asked = now;
    }
  }
  for (const Way& w : ways)
    if (!Past(now, w.m->heard, kStuckMs)) w.link->used += w.used;
  if (!turns.empty()) std::rotate(turns.begin(), turns.begin() + static_cast<ptrdiff_t>(S().first++ % turns.size()), turns.end());
  std::vector<uint8_t> p;
  for (;;) {
    Turn* next = nullptr;
    for (Turn& t : turns) {
      if (t.not_now || t.way->full || t.way->link->full || t.lane->box.Room()) continue;
      if (!next || t.Place() < next->Place() || (t.Place() == next->Place() && t.lane->turn < next->lane->turn)) next = &t;
    }
    if (!next) return;
    Way& w = *next->way;
    OutLane& l = *next->lane;
    const size_t n = l.box.NextSize(), window = kWindow - (n > kSmallPart ? kPartBytes : 0);
    const size_t share = std::max<size_t>(kWindow / w.link->members, kPartBytes);
    if (const size_t whole = l.box.Begins(); whole > kPartBytes && w.open + whole > kMostOpen) {
      next->not_now = true;
    } else if (w.used + n > std::min(window, share)) {
      w.full = true;
    } else if (w.link->used + n > window) {
      w.link->full = true;
    } else if (!l.box.Next(&p) || !SendTo(w.vaddr, next->tag, p)) {
      next->not_now = true;
    } else {
      if (!w.used) w.m->heard = now;
      *w.link->turn = next->Place();
      l.turn = *w.link->turn + n;
      w.open -= l.box.Open();
      l.box.Sent(now);
      l.flight.push_back({++S().parts, static_cast<uint32_t>(n)});
      w.open += l.box.Open();
      if (l.box.Room() && std::exchange(l.skipped, false)) ++S().back[next->tag];
      w.used += static_cast<uint32_t>(n), w.link->used += static_cast<uint32_t>(n);
    }
  }
}

// What a member's PC hears about one mod's messages: that they came, and whether more may come (not until there is room; said before the
// acknowledgment, which lets more go).
void AnswerLocked(uint32_t vaddr, uint16_t tag, const Member& m, InLane& l, bool ack, uint64_t now) {
  const bool hold = m.Full(l);
  if (hold ? !l.told || (ack && Past(now, l.told_ms, kHoldAgainMs)) : l.told)
    if (SendTo(vaddr, tag, {kHold, static_cast<uint8_t>(hold)})) l.told = hold, l.told_ms = now;
  std::vector<uint8_t> p;
  if (l.box.Ack(ack, &p) && !SendTo(vaddr, tag, p)) l.box.NotSaid(p);
}

// The messages that `gone` names are dropped.
template <typename F>
void DropFrom(Member& m, InLane& l, F gone) {
  S().late += std::erase_if(l.came, [&](const Came& c) {
    if (!gone(c)) return false;
    l.came_bytes -= c.Bytes(), m.came_bytes -= c.Bytes();
    return true;
  });
}
// ... of all mods of a member; then its PC hears that there is room again.
template <typename F>
void DropLocked(uint32_t vaddr, Member& m, F gone) {
  for (auto& [tag, l] : m.in) DropFrom(m, l, gone);
  const uint64_t now = NowMs();
  for (auto& [tag, l] : m.in) AnswerLocked(vaddr, tag, m, l, false, now);
}

bool OverLocked(uint32_t stage) { return std::find(S().over.begin(), S().over.end(), stage) != S().over.end(); }

// The stage's end here: a message for it that comes from now on is too late.
void LeaveStageLocked() {
  S().over.push_back(S().stage);
  if (S().over.size() > 64) S().over.pop_front();
  S().stage = 0;
}

// Whether the member is in the game's session, not only in the group: a player elsewhere has no use for a stage's messages.
bool InSession(uint32_t vaddr, uint64_t now) {
  members::Member m;
  if (members::ByVaddr(vaddr, &m)) return true;
  {
    std::lock_guard lock(S().mu);
    if (S().refreshed && !Past(now, S().refreshed, 1000)) return false;
    S().refreshed = now;
  }
  return members::Refresh() && members::ByVaddr(vaddr, &m);
}

int SendAll(Message& m) {
  if (!S().armed.load(std::memory_order_relaxed)) return 0;
  const uint32_t self = vnet::SelfAddress();
  std::vector<uint32_t> to;
  for (const auto& x : vnet::Members())
    if (x.online && x.vaddr && x.vaddr != self && InSession(x.vaddr, NowMs())) to.push_back(x.vaddr);
  if (to.empty()) return 0;
  if (m.what == What::kMessage) {
    std::lock_guard lock(S().mu);
    if (!(m.stage = S().stage)) return static_cast<int>(to.size());
  }
  const std::vector<uint8_t> whole = Encode(m);
  if (whole.size() > kMaxMessage) return kNotSent;
  std::lock_guard lock(S().mu);
  const uint64_t now = NowMs();
  SendLocked();
  std::vector<uint32_t> open;
  for (uint32_t v : to)
    if (S().by[v].out[m.tag].box.Room()) open.push_back(v);
  // A large message takes its time to everyone. The members who have room wait for the others as long as these get kSlowRate, all
  // mods together: what a member lacks of that while it is behind adds up, and only what it acknowledges makes up for it. One who owes
  // kSlowMs of it (dead, broken, or a changed client that answers as little as it can) is passed over. Nothing else tells such a
  // one from a player on a busy link: not a second without a word, and not that the others are quicker. A client changed to stay
  // just within that slows the others down to about kSlowRate, as an honest slow one may (B-fork-net-values-client-stalls).
  bool wait = open.empty();  // (nobody to go on with: the script hears it)
  for (uint32_t v : to) {
    Member& member = S().by[v];
    OutLane& x = member.out[m.tag];
    const bool behind = !x.box.Room() && !open.empty();
    const uint64_t was = x.owed;
    if (behind && x.behind && now > x.looked) x.owed = std::min(x.owed + (now - x.looked) * kSlowRate, kSlowMs * kSlowRate + 1);
    // What it acknowledges of other mods counts too, but not for the time in which it leaves this one out (it wants no more of it, or
    // has gone on past its parts): else one who asks to wait again and again would stop this mod for good.
    const bool left_out = x.held || (!x.flight.empty() && member.seen > x.flight.front().first);
    if (left_out) x.own += x.owed - was;
    const uint64_t mine = x.acked - x.own_paid, others = member.acked - x.paid - mine;
    x.owed -= std::min(x.owed, mine), x.own -= std::min(x.own, mine);
    if (!left_out) x.owed -= std::min(x.owed - x.own, others);
    x.paid = member.acked, x.own_paid = x.acked;
    x.behind = behind, x.looked = now;
    if (x.box.Room() || x.skipped) continue;
    if (!behind || x.owed <= kSlowMs * kSlowRate) {
      wait = true;
      continue;
    }
    x.skipped = true;
    ONLINE_LOG("mods: {} doesn't keep up with the messages of mod #{:04X}: it misses some, the others get them", IpText(v), m.tag);
  }
  if (wait) return ++S().behind, kNotSent;
  if (open.size() < to.size()) ++S().missed;
  for (uint32_t v : open) S().by[v].out[m.tag].box.Push(whole);
  SendLocked();
  ++S().out;
  return static_cast<int>(to.size() - open.size());
}

void Bad(uint32_t from, size_t size) {
  std::lock_guard lock(S().mu);
  if (!S().bad++) ONLINE_LOG("mods: a malformed mod message from {} ({} bytes): ignored", IpText(from), size);
}

// A whole message of the member's mod `tag`, `local` here.
void OnWhole(uint32_t from, uint16_t tag, uint16_t local, const std::vector<uint8_t>& whole) {
  Came c{0, {}};
  if (!Decode(whole.data(), whole.size(), &c.m) || c.m.tag != tag) return Bad(from, whole.size());
  if (c.m.what == What::kValue) {
    const auto read = S().read.load();
    Kept kept = read ? read(c.m.value) : nullptr;
    std::lock_guard lock(S().mu);
    ++S().values_in;
    const auto m = S().by.find(from);
    if (kept && m != S().by.end() && m->second.in.count(tag)) m->second.Keep(tag, c.m.number, std::move(kept), c.m.value.size());
    return;
  }
  c.m.tag = local;
  std::lock_guard lock(S().mu);
  ++S().in;
  c.played = S().played;
  const auto by = S().by.find(from);
  if (by == S().by.end()) return;  // (it left meanwhile)
  Member& m = by->second;
  const auto lane = m.in.find(tag);
  if (lane == m.in.end()) return;
  InLane& l = lane->second;
  const uint32_t here = S().stage;
  if (c.m.stage != here && OverLocked(c.m.stage)) return void(++S().late);
  // (its mod goes from stage to stage: what it sent before the first message for this one was for an earlier one)
  if (c.m.stage == here && !l.came.empty() && l.came.front().m.stage != here)
    DropFrom(m, l, [&](const Came& x) { return x.m.stage != here; });
  // (full: what was half way or on the way still has room; past that it sends though it was asked not to)
  if (l.came_bytes > kWaitingBytes + kMaxMessage || m.came_bytes > kAllWaitingBytes + kMaxMessage + kMostOpen)
    return void(++S().late);
  m.Put(l, std::move(c), false);
}

void OnPacket(uint32_t from, const uint8_t* data, size_t size) {  // (pump thread)
  if (size < 3) return Bad(from, size);
  const uint16_t tag = static_cast<uint16_t>(data[0] << 8 | data[1]);
  const uint8_t what = data[2];
  const uint8_t* rest = data + 3;
  const size_t n = size - 3;
  if (what == kPart) {
    // (its mod table came before it on the same lane; without the mod here its messages end here, and the players hear of it)
    const bool message = n > 5 && (rest[0] & 1) && rest[5] == static_cast<uint8_t>(What::kMessage);
    uint16_t local = 0;
    if (!modsync::FromMember(from, tag, &local, message)) {
      Inbox none;
      std::vector<uint8_t> w, p;
      none.Part(rest, n, &w);
      if (none.Ack(true, &p)) SendTo(from, tag, p);
      return;
    }
    std::vector<uint8_t> whole;
    Inbox::Got got;
    {
      std::lock_guard lock(S().mu);
      Member& m = S().by[from];
      InLane& l = m.Lane(tag, local);
      got = l.box.Part(rest, n, &whole);
      size_t open = 0;
      for (const auto& [t, x] : m.in) open += x.box.Open();
      if (got == Inbox::Got::kMore && open > kMostOpen) l.box.Drop(), got = Inbox::Got::kBad;
    }
    if (got == Inbox::Got::kWhole) OnWhole(from, tag, local, whole);
    if (got == Inbox::Got::kBad) Bad(from, size);
    std::lock_guard lock(S().mu);
    const auto m = S().by.find(from);
    if (m == S().by.end()) return;  // (it left meanwhile)
    const uint64_t now = NowMs();
    // (at once: the sender's part of the window may be a small one)
    for (auto& [t, l] : m->second.in) AnswerLocked(from, t, m->second, l, true, now);
    return;
  }
  {
    std::lock_guard lock(S().mu);
    const auto m = S().by.find(from);
    if (what == kAsk) {  // (whatever it was told before)
      InLane* in = nullptr;
      if (m != S().by.end())
        if (const auto l = m->second.in.find(tag); l != m->second.in.end()) in = &l->second;
      const bool hold = in && m->second.Full(*in);
      if (SendTo(from, tag, {kHold, static_cast<uint8_t>(hold)}) && in) in->told = hold, in->told_ms = NowMs();
      return;
    }
    if (m == S().by.end()) return;
    if (what == kGone) {
      if (const auto l = m->second.in.find(tag); l != m->second.in.end()) l->second.box.Drop();
      return;
    }
    const auto l = m->second.out.find(tag);
    uint32_t bytes = 0;
    if (what == kAck && ReadAck(rest, n, &bytes) && bytes) {
      if (l == m->second.out.end()) return;
      const uint64_t now = NowMs();
      m->second.Acked(l->second, bytes, now);
      return SendLocked();  // (what waited goes on)
    }
    if (what == kHold && n == 1) {
      if (l == m->second.out.end()) return;
      l->second.held = rest[0] != 0, l->second.asked = NowMs();
      if (!rest[0]) SendLocked();
      return;
    }
  }
  Bad(from, size);
}

}  // namespace

void Arm(bool on) {
  if (S().armed.load() || !on) return;
  {
    std::lock_guard lock(S().mu);
    S().by.clear();
    S().link_turn.clear(), S().back.clear();
    S().ticked = S().refreshed = 0;
    S().stage = 0, S().over.clear();
  }
  side::SetKindHandler(kKind, &OnPacket);
  S().armed.store(true);
}

void Disarm() {
  if (!S().armed.exchange(false)) return;
  side::SetKindHandler(kKind, nullptr);
  std::lock_guard lock(S().mu);
  ONLINE_LOG("mods: {} messages and values out, {} messages and {} values in, {} malformed; {} times a link was behind, {} "
             "went without a member that was; {} came too late or for nobody here",
             S().out, S().in, S().values_in, S().bad, S().behind, S().missed, S().late);
  S().by.clear();
}

void Forget(uint32_t vaddr) {
  std::lock_guard lock(S().mu);
  S().by.erase(vaddr);
}

void StageBegan(uint32_t seed) {
  if (!S().armed.load(std::memory_order_relaxed)) return;
  std::lock_guard lock(S().mu);
  if (S().stage) LeaveStageLocked();
  std::erase(S().over, seed);
  S().stage = seed;
  for (auto& [v, m] : S().by) {
    m.absent = false;
    DropLocked(v, m, [&](const Came& c) { return c.m.stage != seed; });
    for (auto& [tag, l] : m.in)
      for (Came& c : l.came) c.played = S().played;  // (its wait is one in this stage)
    for (auto& [tag, l] : m.out) l.held = false;  // (it says so again if it is still so)
  }
  SendLocked();
}

void StageLeft() {
  if (!S().armed.load(std::memory_order_relaxed)) return;
  std::lock_guard lock(S().mu);
  // (left before it began: its seed isn't known here, and what waits was for it. Else what is for another stage is early: it stays)
  const uint32_t was = S().stage;
  if (was) LeaveStageLocked();
  for (auto& [v, m] : S().by) DropLocked(v, m, [&](const Came& c) { return !was || c.m.stage == was; });
}

int SendText(uint16_t tag, const char* name, size_t name_size, const uint8_t* value, size_t size) {
  Message m;
  m.what = What::kMessage, m.tag = tag, m.name.assign(name, name_size), m.value.assign(value, value + size);
  return SendAll(m);
}

int SendValue(uint16_t tag, uint32_t number, const uint8_t* value, size_t size) {
  Message m;
  m.what = What::kValue, m.tag = tag, m.number = number, m.value.assign(value, value + size);
  return SendAll(m);
}

void SetValueReader(Kept (*read)(const std::vector<uint8_t>& value)) { S().read.store(read); }

uint32_t Back(uint16_t tag) {
  std::lock_guard lock(S().mu);
  const auto n = S().back.find(tag);
  return n == S().back.end() ? 0 : n->second;
}

Kept Value(uint32_t vaddr, uint32_t number) {
  std::lock_guard lock(S().mu);
  const auto m = S().by.find(vaddr);
  if (m == S().by.end()) return nullptr;
  for (const auto& [tag, l] : m->second.in)
    if (const auto v = l.values.find(number); v != l.values.end()) return v->second.first;
  return nullptr;
}

void Tick(bool playing) {
  if (!S().armed.load(std::memory_order_relaxed)) return;
  std::lock_guard lock(S().mu);
  const uint64_t now = NowMs();
  if (playing && S().ticked && now > S().ticked) S().played += std::min(now - S().ticked, kLongFrame);
  S().ticked = now;
  for (auto& [v, m] : S().by) {
    m.waits = false;
    for (auto& [tag, l] : m.in) AnswerLocked(v, tag, m, l, true, now);
  }
  SendLocked();
}

bool Next(const std::function<Taken(uint32_t vaddr, const Message&)>& fn) {
  if (!S().armed.load(std::memory_order_relaxed)) return false;
  // (the next one after the last one's, else the first)
  const auto after = [](auto& in, auto last, auto has) {
    auto it = in.end();
    for (auto k = in.begin(); k != in.end(); ++k) {
      if (!has(k->second)) continue;
      if (it == in.end()) it = k;
      if (k->first > last) return k;
    }
    return it;
  };
  const auto waiting = [](const InLane& l) { return !l.came.empty() && l.came.front().m.stage == S().stage; };
  std::unique_lock lock(S().mu);
  if (!S().stage) return false;
  for (;;) {
    auto it = after(S().by, S().turn, [&](const Member& m) {
      return !m.waits && std::any_of(m.in.begin(), m.in.end(), [&](const auto& l) { return waiting(l.second); });
    });
    if (it == S().by.end()) return false;
    Member& m = it->second;
    const auto lane = after(m.in, m.turn, waiting);
    const uint32_t from = S().turn = it->first;
    const uint16_t tag = m.turn = lane->first;
    Came c = m.Pop(lane->second);
    const uint64_t life = m.life;
    lock.unlock();
    const Taken taken = fn(from, c.m);
    if (taken == Taken::kDone) return true;
    lock.lock();
    it = S().by.find(from);
    if (it == S().by.end() || it->second.life != life) continue;  // (it left meanwhile, or came back since)
    const auto back = it->second.in.find(tag);
    if (back == it->second.in.end()) continue;
    if (S().stage != c.m.stage || Past(S().played, c.played, kWaitMs)) {
      ++S().late;
      if (S().stage == c.m.stage && !std::exchange(it->second.absent, true))
        ONLINE_LOG("mods: {} has no player in this stage: its messages are left out", IpText(from));
      continue;
    }
    it->second.waits = true;
    it->second.Put(back->second, std::move(c), true);
  }
}

}  // namespace online::game::modmsg
