// OpenHoD online: six faults of the game's own network library (the session code at 8279xxxx) that a joining player
// meets: a crash, a freeze (B-fork-netlib-refused-joiner-crash, B-fork-netlib-joiner-freeze), a refused join
// (B-fork-healthy-join-refused), a place that stays taken (B-fork-netlib-dead-player-keeps-place) and a room that ends
// after two busy minutes (B-fork-netlib-queue-clock), and a host change that leaves an open join behind
// (B-fork-netlib-host-change-waits, see also newmember_game.cpp). All only change how this PC keeps its own books: the messages stay the library's
// own, and the other PCs don't need the fix.
//
// 1. The crash. A message that waits for its delivery or its answer is held by one reference for each event to come.
//    When a player's link is given up, sub_82797D10 completes everything that waits on the link at once, and the link
//    is released: what waits on a released link never comes. sub_8279D1E0 (a player is lost) does the first half also
//    when the link stays: for a player who was to be reached through another one while this PC itself is still joining,
//    as long as an operation counts on that player. The link then brings the same events again, the message loses its
//    references twice, is freed, and the next event calls into freed memory. So there nothing is completed early: the
//    link's own events do it, and if the link is released before they have come (sub_8279B5E8), what still waits is
//    completed right then.
//
// 2. The freeze. Every player has one timer, for whatever is waited for with it. Two functions start it without a look
//    whether it runs: sub_82799F38, which asks other players to pass on what can't reach its receiver, and
//    sub_8279DC90, a player's answer about who it lost. For a player whose connection was still being made it runs. Put
//    into the list of running timers a second time, it ties the list into a ring, and the next one who looks for its
//    place there never comes out. So the running one is taken out first, with the reference it held. One that is due
//    already waits in a list of its own for its event (sub_827A5AE8). That list would never end either. It isn't
//    started again: its event comes next and uses the reference and the flag.
//
// 3. The refused join. A newcomer is in as soon as it has met every member, and sends its first lobby message. The host
//    confirms it only when the older members have answered as well. A message that must arrive and comes before that
//    makes the host drop the newcomer (sub_8279F350, 0x807A1002). (Older members wait with such messages, see
//    newmember_game.cpp; the host's own link isn't paused, because it must hear when the newcomer leaves.) So the host
//    keeps the message, and hands it out as the link's next event once the newcomer is confirmed or lost. A link gives
//    nothing more until its last event is given back (sub_827A51D0), so everything after it waits, in order.
//    Not so for a newcomer whose join a host began who is gone since: the new host can only decide it with what this
//    newcomer tells it after that message (B-fork-netlib-host-change-waits). The library drops it as before, and it can
//    join again.
//
// 4. The dead player who keeps its place. A newcomer whose link ends before the host has made its add is looked for by its
//    address among the running adds (sub_8279B5E8 > sub_827A2D98). When the same PC has an older add there (it was lost
//    and came again), that one is found and the new player is left to it, though it is another player's: nobody removes
//    the new one, and it keeps one of the room's places for good. So only an add of this very player counts there; with
//    none the library removes the player itself, as it does for an address it doesn't find.
//
// 5. The clock of the joins and leaves. A session ends itself (0x807A100A) when its list of running operations stands still
//    for 120 s: the clock (session +60) starts with the list's first operation, and starts again when a new one goes in
//    front of it. It isn't started again when the first one is done and others wait behind it, only stopped when the list
//    is empty. So two minutes of joins and leaves without a gap end a healthy room. Now the next one in front gets its
//    full time.
//
// 6. The question asked twice. When the host is gone, the new one goes through the open joins and leaves and asks the
//    players whose answer it doesn't have (sub_827A4B18). When one of them is decided on the way, it starts again at the
//    first, and asks for the ones it has just asked for once more, with one more reference to the operation. It also asks
//    again for a leave that this PC begins itself on the way. The references are given back by the first answers
//    only, once. The operation then stays for good and holds every player: who leaves is never taken out of the list,
//    and nobody can join any more. So nobody is asked again while the question is still out.
#include <rex/ppc/context.h>
#include <rex/ppc/hook.h>
#include <rex/ppc/recompiled_code.h>

#include <algorithm>
#include <atomic>
#include <chrono>
#include <cstring>
#include <mutex>
#include <vector>

#include "netlib_game.h"
#include "vnet.h"

#if defined(HOD_PORT_TEST)
#define NETLIB_LOG(...) (void)0
#else
#include <rex/logging/log_category.h>
#define NETLIB_LOG(...) REXLOG_INFO(__VA_ARGS__)
#endif

REX_EXTERN(sub_827A16F8);         // takes a timer out of the list of running ones (r3): 0, or an error if it isn't in one
REX_EXTERN(sub_827A51D0);         // gives an event back to its link (r3)
REX_EXTERN(__imp__sub_8279F350);  // a message has come from a player (r3 session, r4 its event, r5 what the game gets)
REX_EXTERN(__imp__sub_827A51A0);  // the next event of any link (r3 the session's end of all links, r4 ms, r5 the event)
REX_EXTERN(__imp__sub_82797D10);  // completes everything that waits on a player's link (r3 session, r4 player)
REX_EXTERN(__imp__sub_827A5210);  // releases a link (r3)
REX_EXTERN(sub_827A3100);         // gives a reference to an operation back (r3 the operations, r4 the operation)
REX_EXTERN(__imp__sub_827A2D98);  // the running operation for an address (r3 the operations, r4 its kind, r5 the address)
REX_EXTERN(__imp__sub_827A32E0);  // takes an operation out of the list of running ones
REX_EXTERN(__imp__sub_827A4B18);  // the new host goes through the running operations (r3 the operations)
REX_EXTERN(__imp__sub_8279A4F8);  // asks players about an operation (r3 the operations, r4 it, r5 the players' place in it)
REX_EXTERN(__imp__sub_827A1618);  // starts a timer (r3 timer, r4 the processor's list or -1, r5 ms)

namespace {
// who calls: the return addresses
constexpr uint32_t kFromPlayerLost = 0x8279D25C;                          // sub_8279D1E0's call of sub_82797D10
constexpr uint32_t kFromPassOn1 = 0x8279A0FC, kFromPassOn2 = 0x8279A29C;  // sub_82799F38's calls of sub_827A1618
constexpr uint32_t kFromAnswer = 0x8279DEB0;                              // sub_8279DC90's
constexpr uint32_t kFromLinkEnded = 0x8279B8EC;  // sub_8279B5E8's search for an add with the player's address
constexpr uint32_t kOperationTime = 0x828EF4F8;  // how long the first operation may take, in ms (the library's own value)
constexpr uint32_t kFromGoThrough = 0x827A4CE8;  // sub_827A4B18's questions
constexpr uint32_t kClockRuns = 0x10000000;  // the operations' +92

uint32_t Load(const uint8_t* base, uint32_t address) {  // (session memory: far below the 0xE0000000 mirror)
  uint32_t v;
  std::memcpy(&v, base + address, sizeof(v));
  return __builtin_bswap32(v);
}
void Store(uint8_t* base, uint32_t address, uint32_t value) {
  value = __builtin_bswap32(value);
  std::memcpy(base + address, &value, sizeof(value));
}
// One reference more or less, as the library counts them (lwarx / stwcx.: its events may come on another thread).
void AddReference(uint8_t* base, uint32_t address, int32_t by) {
  auto* at = reinterpret_cast<std::atomic<uint32_t>*>(base + address);
  uint32_t was = at->load();
  while (!at->compare_exchange_weak(was, __builtin_bswap32(__builtin_bswap32(was) + static_cast<uint32_t>(by)))) {
  }
}

PPCContext Below(const PPCContext& ctx) {  // for a call of our own: a frame below the caller's
  PPCContext c = ctx;
  c.r1.u64 = ctx.r1.u32 - 0x100;
  return c;
}

struct Waiting {  // a link that still has to bring its events
  uint32_t link, session, player;
};
struct Early {  // a message of a player who isn't confirmed yet
  uint32_t event, link, session, player;
  std::chrono::steady_clock::time_point came;
};
std::mutex g_mutex;
std::vector<Waiting> g_waiting;
std::vector<Early> g_early;
struct Asked {  // an operation whose players were asked while the new host goes through them
  uint32_t operations, operation, last;
  bool again;
};
std::vector<Asked> g_asked;

// player +288
constexpr uint32_t kUnconfirmed = 0x80000000, kNotMet = 0x20000000,
                   kGone = 0x07800000;  // lost, its link ended, to be removed, has said goodbye

// is this PC the host, and did another one begin the add of this player? (an operation +20: who began it; session +24 this
// PC's id, +28 the host's)
bool FromOldHost(const uint8_t* base, uint32_t session, uint32_t player) {
  if (Load(base, session + 24) != Load(base, session + 28)) return false;  // (a member: the host's own newcomer)
  for (const uint32_t list : {session + 8 + 28, session + 8 + 36})  // the running ones, and those that wait for their turn
    for (uint32_t e = Load(base, list); e && e != list; e = Load(base, e)) {
      const uint32_t op = e - 4;
      if (base[op + 56] == 1 && Load(base, op + 52) == player) return Load(base, op + 20) != Load(base, session + 24);
    }
  return false;
}

bool StillEarly(const uint8_t* base, uint32_t session, uint32_t player) {
  return (Load(base, player + 288) & (kUnconfirmed | kNotMet | kGone)) == kUnconfirmed &&
         Load(base, session + 148) == 1 &&  // this PC is in the session
         !FromOldHost(base, session, player);
}
}  // namespace

void online::game::netlib::NewLaunch() {
  std::lock_guard lock(g_mutex);
  g_waiting.clear();
  g_early.clear();
  g_asked.clear();
}

REX_HOOK_RAW(sub_82797D10) {  // 1.
  const Waiting w{Load(base, ctx.r4.u32 + 72), ctx.r3.u32, ctx.r4.u32};
  const bool put_off = static_cast<uint32_t>(ctx.lr) == kFromPlayerLost && ::online::vnet::Started();
  {
    std::lock_guard lock(g_mutex);
    std::erase_if(g_waiting, [&](const Waiting& o) { return o.link == w.link; });
    if (put_off) g_waiting.push_back(w);
  }
  if (!put_off) __imp__sub_82797D10(ctx, base);
}

REX_HOOK_RAW(sub_827A5210) {
  Waiting w{};
  uint32_t early = 0;
  {
    std::lock_guard lock(g_mutex);
    std::erase_if(g_early, [&](const Early& e) {
      if (e.link != ctx.r3.u32) return false;
      early = e.event;
      return true;
    });
    std::erase_if(g_waiting, [&](const Waiting& o) {
      if (o.link != ctx.r3.u32) return false;
      w = o;
      return true;
    });
  }
  if (w.link && Load(base, w.player + 72) == w.link) {  // (the player lives as long as it has its link)
    PPCContext c = Below(ctx);
    c.r3.u64 = w.session;
    c.r4.u64 = w.player;
    __imp__sub_82797D10(c, base);
  }
  if (early) {
    PPCContext c = Below(ctx);
    c.r3.u64 = early;
    sub_827A51D0(c, base);
  }
  __imp__sub_827A5210(ctx, base);
}

REX_HOOK_RAW(sub_827A1618) {  // 2.
  const uint32_t from = static_cast<uint32_t>(ctx.lr);
  if ((from == kFromPassOn1 || from == kFromPassOn2 || from == kFromAnswer) && ::online::vnet::Started()) {
    const uint32_t timer = ctx.r3.u32, player = timer - 96;
    PPCContext c = Below(ctx);
    sub_827A16F8(c, base);
    const bool ran = !c.r3.u32, due = !ran && Load(base, timer + 4) != timer + 4;
    if (ran || due) AddReference(base, player, -1);  // (the caller has just taken one for this start)
    if (due) return;
  }
  __imp__sub_827A1618(ctx, base);
}

REX_HOOK_RAW(sub_8279F350) {  // 3.
  const uint32_t session = ctx.r3.u32, event = ctx.r4.u32, player = Load(base, event + 12);
  if (::online::vnet::Started() && (Load(base, event + 36) & 1) && StillEarly(base, session, player)) {
    std::lock_guard lock(g_mutex);
    g_early.push_back({event, Load(base, player + 72), session, player, std::chrono::steady_clock::now()});
    ctx.r3.u64 = 0;
    return;
  }
  const uint32_t flags = Load(base, player + 288);
  if ((Load(base, event + 36) & 1) && (flags & kUnconfirmed) && !(flags & kGone))
    NETLIB_LOG("[online] player {:X} is dropped: its message came before its join was confirmed (flags {:08X}, state {})",
               Load(base, player + 60), flags, Load(base, session + 148));
  __imp__sub_8279F350(ctx, base);
}

REX_HOOK_RAW(sub_827A51A0) {
  Early out{};
  {
    std::lock_guard lock(g_mutex);
    for (auto e = g_early.begin(); e != g_early.end(); ++e) {
      if (Load(base, e->session + 168) != ctx.r3.u32 || StillEarly(base, e->session, e->player)) continue;
      out = *e;
      g_early.erase(e);
      break;
    }
  }
  if (!out.event) return __imp__sub_827A51A0(ctx, base);
  [[maybe_unused]] const auto waited = std::chrono::steady_clock::now() - out.came;
  NETLIB_LOG("[online] a newcomer's message came {} ms before its join was decided and waited (player {:X}, {})",
             std::chrono::duration_cast<std::chrono::milliseconds>(waited).count(), Load(base, out.player + 60),
             Load(base, out.player + 288) & (kUnconfirmed | kGone) ? "not confirmed" : "confirmed");
  Store(base, ctx.r5.u32, out.event);
  ctx.r3.u64 = 0;
}

// an operation +56 its kind (1 an add), +57 the newcomer's address (38 bytes), +52 its player; +4 its place in the list
REX_HOOK_RAW(sub_827A2D98) {  // 4.
  const uint32_t list = ctx.r3.u32 + 28, address = ctx.r5.u32, player = ctx.r31.u32, operations = ctx.r3.u32;
  const bool link_ended = static_cast<uint32_t>(ctx.lr) == kFromLinkEnded && ::online::vnet::Started();
  __imp__sub_827A2D98(ctx, base);
  const uint32_t found = ctx.r3.u32;
  if (!link_ended || !found) return;
  const auto other = [&](uint32_t op) { return Load(base, op + 52) && Load(base, op + 52) != player; };
  if (!other(found)) return;
  uint32_t own = 0;
  for (uint32_t e = Load(base, found + 4); e && e != list; e = Load(base, e)) {
    const uint32_t op = e - 4;
    if (base[op + 56] != 1 || other(op) || std::memcmp(base + op + 57, base + address, 38)) continue;
    own = op;
    break;
  }
  if (own) AddReference(base, own, 1);  // (the caller gives the reference back)
  PPCContext c = Below(ctx);
  c.r3.u64 = operations;
  c.r4.u64 = found;
  sub_827A3100(c, base);
  ctx.r3.u64 = own;
  NETLIB_LOG("[online] a newcomer is lost whose PC has an older join open: {}", own ? "its own join ends it" : "removed");
}

REX_HOOK_RAW(sub_827A32E0) {  // 5. an operation leaves the list (r3 the operations, r4 the operation)
  const uint32_t operations = ctx.r3.u32, list = operations + 28;
  const bool first = Load(base, list) == ctx.r4.u32 + 4;
  __imp__sub_827A32E0(ctx, base);
  if (!first || Load(base, list) == list || !(Load(base, operations + 92) & kClockRuns) || !::online::vnet::Started()) return;
  PPCContext c = Below(ctx);
  c.r3.u64 = operations + 52;
  sub_827A16F8(c, base);
  if (c.r3.u32) return;  // it is due already: its event comes next
  c = Below(ctx);
  c.r3.u64 = operations + 52;
  c.r4.s64 = -1;
  c.r5.u64 = Load(base, kOperationTime);
  __imp__sub_827A1618(c, base);
}

REX_HOOK_RAW(sub_827A4B18) {  // 6.
  const uint32_t operations = ctx.r3.u32;
  const auto forget = [&] {
    std::lock_guard lock(g_mutex);
    std::erase_if(g_asked, [&](const Asked& a) { return a.operations == operations; });
  };
  forget();
  if (::online::vnet::Started()) {
    std::lock_guard lock(g_mutex);
    g_asked.push_back({operations, 0, 0, false});  // (it goes through them now)
  }
  __imp__sub_827A4B18(ctx, base);
  forget();
}

REX_HOOK_RAW(sub_8279A4F8) {
  const uint32_t operations = ctx.r3.u32, operation = ctx.r4.u32, place = ctx.r5.u32;
  const bool going_through = static_cast<uint32_t>(ctx.lr) == kFromGoThrough;
  bool again = false, first = false;
  if (::online::vnet::Started()) {
    std::lock_guard lock(g_mutex);
    const auto find = [&](uint32_t op) {
      return std::find_if(g_asked.begin(), g_asked.end(),
                          [&](const Asked& a) { return a.operations == operations && a.operation == op; });
    };
    if (find(0) != g_asked.end()) {
      auto a = find(operation);
      if (a == g_asked.end()) {
        g_asked.push_back({operations, operation, going_through ? place : 0xFFFFFFFF, false});  // (a new one: all at once)
      } else if (!going_through) {
        a->last = 0xFFFFFFFF, a->again = false;  // (another operation at the address of one that is gone)
      } else {
        first = place <= a->last;  // (the places are asked in order: it has started over)
        again = a->again |= first;
        a->last = place;
      }
    }
  }
  if (!again) return __imp__sub_8279A4F8(ctx, base);
  if (first) {
    AddReference(base, operation, -1);  // (taken for these questions; the caller has its own)
    NETLIB_LOG("[online] the new host has asked about join or leave {} already", Load(base, operation + 36));
  }
  ctx.r3.u64 = 0;
}
