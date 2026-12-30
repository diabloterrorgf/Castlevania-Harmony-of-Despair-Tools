// openhod: six faults of the game's network library (src/online/game/netlib_game.cpp, B-fork-netlib-refused-joiner-
// crash, B-fork-netlib-joiner-freeze, B-fork-healthy-join-refused, B-fork-netlib-dead-player-keeps-place,
// B-fork-netlib-queue-clock and B-fork-netlib-host-change-waits). Runs the library's own "a player is lost", "ask
// others to pass on", "a message has come" and timer functions (copies of the originals); what else they call is a fake here. The whole library ran in a simulator when
// the fixes were made: see the bugs' rows.
#include "gen_harness.h"

#include "../../online/game/netlib_game.h"

#define CALLS(X)                                                                                                    \
  X(__savegprlr_20) X(__restgprlr_20) X(__savegprlr_26) X(__restgprlr_26) X(__savegprlr_29) X(__restgprlr_29)       \
  X(__imp__RtlEnterCriticalSection) X(__imp__RtlLeaveCriticalSection) X(sub_82764FD0) X(sub_827A0948)               \
  X(sub_82792C80) X(sub_82792E38) X(sub_82797D10) X(sub_82797DA8) X(sub_8279B5E8) X(sub_8279CE78) X(sub_827A0CA8)   \
  X(sub_827A0DC0) X(sub_827A12D8) X(sub_827A1418) X(sub_827A1560) X(sub_827A17D8) X(sub_827A1840) X(sub_827A1B58)   \
  X(sub_827A1BF0) X(sub_827A5188) X(sub_827A55E0) X(sub_827A5210) X(sub_827A1618) X(sub_827A16F8)       \
  X(__savegprlr_22) X(__restgprlr_22) X(sub_8279BE00) X(sub_8279D1E0) X(sub_827A51D0) X(sub_827A5270) X(sub_827A59A8) \
  X(sub_8279F350) X(sub_827A51A0) X(__savegprlr_17) X(__restgprlr_17) X(sub_827A2D98) X(sub_827A32E0) X(sub_827A3100)  \
  X(sub_827A3348) X(sub_827A3638) X(sub_827A3CA0) X(sub_827A4B18) X(sub_8279A4F8)
#define DECLARE(name) extern "C" REX_FUNC(name);
CALLS(DECLARE)

#include "gen/netlib.inc"
#include "gen/netlib_timer.inc"
#include "gen/netlib_message.inc"
#include "gen/netlib_operations.inc"

static bool g_started = true;
namespace online::vnet {
bool Started() { return g_started; }
}  // namespace online::vnet

namespace {
constexpr u32 kSession = 0x40000000, kHost = 0x40001000, kLost = 0x40002000, kOther = 0x40003000, kMessage = 0x40004000;
constexpr u32 kTimers = 0x40005000, kList = 0x40005100, kStack = 0x40010000, kLink = 0x4000A640, kLink2 = 0x4000B640;
constexpr u32 kPassedOn = 0x40006000;  // the players the host passes on for
u32 g_now = 1000;
std::vector<u32> g_back;    // events given back to their links
u32 g_dropped = 0;          // why a player was dropped
constexpr u32 kOperations = kSession + 8;
std::vector<u32> g_asked;   // whose answers were asked for: the places of the players in the operation
u32 g_decided = 0;          // an operation that is decided while the new host goes through them
std::vector<u32> g_events;  // what happened to links, in order: the player whose messages were completed; a link released
}  // namespace

#define FAKE(name) extern "C" REX_FUNC(name)
FAKE(__savegprlr_20) { gen___savegprlr_20(ctx, base); }
FAKE(__restgprlr_20) { gen___restgprlr_20(ctx, base); }
FAKE(__savegprlr_26) { gen___savegprlr_26(ctx, base); }
FAKE(__restgprlr_26) { gen___restgprlr_26(ctx, base); }
FAKE(__savegprlr_29) { gen___savegprlr_29(ctx, base); }
FAKE(__restgprlr_29) { gen___restgprlr_29(ctx, base); }
FAKE(__savegprlr_22) { gen___savegprlr_22(ctx, base); }
FAKE(__restgprlr_22) { gen___restgprlr_22(ctx, base); }
FAKE(__savegprlr_17) { gen___savegprlr_17(ctx, base); }
FAKE(__restgprlr_17) { gen___restgprlr_17(ctx, base); }
FAKE(__imp__sub_827A2D98) { gen_sub_827A2D98(ctx, base); }
FAKE(__imp__sub_827A32E0) { gen_sub_827A32E0(ctx, base); }
FAKE(__imp__sub_827A4B18) { gen_sub_827A4B18(ctx, base); }
FAKE(__imp__sub_8279A4F8) { g_asked.push_back(ctx.r5.u32), ctx.r3.u64 = 0; }
FAKE(sub_827A3100) { REX_STORE_U32(ctx.r4.u32, REX_LOAD_U32(ctx.r4.u32) - 1); }
FAKE(sub_827A3638) {  // an answer: this one decides the operation, which leaves the list
  ctx.r3.u64 = 0;
  if (ctx.r4.u32 != g_decided) return;
  REX_STORE_U32(ctx.r8.u32, 1);
  PPCContext c = ctx;
  c.r1.u64 = ctx.r1.u32 - 0x100, c.r3.u64 = kOperations, c.r4.u64 = g_decided;
  gen_sub_827A32E0(c, base);
}
FAKE(__imp__sub_8279F350) { gen_sub_8279F350(ctx, base); }
FAKE(__imp__sub_827A51A0) { ctx.r3.u64 = 1; }  // no link has an event
FAKE(sub_827A51D0) { g_back.push_back(ctx.r3.u32); }
FAKE(sub_8279D1E0) { g_dropped = ctx.r5.u32; ctx.r3.u64 = 0; }
FAKE(__imp__RtlEnterCriticalSection) {}
FAKE(__imp__RtlLeaveCriticalSection) {}
FAKE(__imp__sub_827A1618) { gen_sub_827A1618(ctx, base); }
FAKE(sub_827A16F8) { gen_sub_827A16F8(ctx, base); }
FAKE(__imp__sub_82797D10) { g_events.push_back(ctx.r4.u32); }
FAKE(__imp__sub_827A5210) { g_events.push_back(ctx.r3.u32); }
FAKE(sub_82764FD0) { ctx.r3.u64 = g_now; }
#define RETURNS_0(name) FAKE(name) { ctx.r3.u64 = 0; }
RETURNS_0(sub_827A0948) RETURNS_0(sub_82792C80) RETURNS_0(sub_82792E38) RETURNS_0(sub_8279CE78) RETURNS_0(sub_8279B5E8)
RETURNS_0(sub_827A0DC0) RETURNS_0(sub_827A17D8) RETURNS_0(sub_827A1840) RETURNS_0(sub_827A1B58) RETURNS_0(sub_827A1BF0)
FAKE(sub_82797DA8) { ctx.r3.u64 = kHost; }  // who can pass on for this player
FAKE(sub_827A0CA8) {                        // adds a player to a list
  const u32 n = REX_LOAD_U32(ctx.r3.u32 + 8);
  REX_STORE_U32(REX_LOAD_U32(ctx.r3.u32) + 4 * n, ctx.r4.u32);
  REX_STORE_U32(ctx.r3.u32 + 8, n + 1);
  ctx.r3.u64 = 0;
}
FAKE(sub_827A1418) { REX_STORE_U32(ctx.r3.u32 + 232, ctx.r4.u32); }
FAKE(sub_827A55E0) { ctx.r3.u64 = kMessage; }
#define NOT_REACHED(name) \
  FAKE(name) { std::printf("FAIL: %s called\n", #name); std::abort(); }
NOT_REACHED(sub_8279BE00) NOT_REACHED(sub_827A5270) NOT_REACHED(sub_827A59A8)
NOT_REACHED(sub_827A3348) NOT_REACHED(sub_827A3CA0)
NOT_REACHED(sub_827A12D8) NOT_REACHED(sub_827A1560) NOT_REACHED(sub_827A5188)

int main() {
  gen_harness::GuestMem m;
  m.Map(kSession, 0x20000);
  const auto call = [&](PPCFunc* f, u32 r3, u32 r4 = 0, u32 r5 = 0, u32 r6 = 0, u32 lr = 0) {
    PPCContext c{};
    c.r1.u64 = kStack, c.msr = 0x8000, c.lr = lr;
    c.r3.u64 = r3, c.r4.u64 = r4, c.r5.u64 = r5, c.r6.u64 = r6;
    f(c, m.base());
    return c.r3.u32;
  };

  // ---- 1. a player is lost who has a link and was to be reached through the host, while this PC is still joining
  const auto lost = [&](u32 link = kLink) {
    g_events.clear();
    m.W32(kSession + 396, 0x20000000), m.W32(kSession + 324, 1);
    m.W32(kHost + 172, 1);
    m.W32(kLost, 4), m.W32(kLost + 72, link), m.W32(kLost + 180, 0), m.W32(kLost + 232, kHost), m.W32(kLost + 236, 0);
    m.W32(kLost + 288, 0xC0002000);
    call(gen_sub_8279D1E0, kSession, kLost, 0x807A1018);
  };
  using Events = std::vector<u32>;
  g_started = false;
  lost();
  EXPECT(g_events == Events{kLost}, "original: completed at once, though the link stays and brings the events again");
  EXPECT(m.R32(kLost + 232) == 0 && m.R32(kLost + 72) == kLink, "original: the link stays");
  g_started = true;
  lost();
  EXPECT(g_events.empty(), "the fix leaves it to the link");
  call(sub_827A5210, kLink2);
  EXPECT(g_events == Events{kLink2}, "another link's release");
  g_events.clear();
  call(sub_827A5210, kLink);
  EXPECT(g_events == (Events{kLost, kLink}), "completed right before the release");
  g_events.clear();
  call(sub_827A5210, kLink);
  EXPECT(g_events == Events{kLink}, "only once");
  lost(), lost();
  call(sub_827A5210, kLink);
  EXPECT(g_events == (Events{kLost, kLink}), "lost twice: completed once");
  lost();
  m.W32(kLost + 72, 0);
  call(sub_827A5210, kLink);
  EXPECT(g_events == Events{kLink}, "the player has no link any more");
  g_events.clear();
  call(sub_82797D10, kSession, kLost, 0, 0, 0x82799D14);
  EXPECT(g_events == Events{kLost}, "the other caller releases the link itself: at once");
  lost();
  call(sub_82797D10, kSession, kLost, 0, 0, 0x82799D14);
  call(sub_827A5210, kLink);
  EXPECT(g_events == (Events{kLost, kLink}), "put off, then that caller: once");

  // ---- 2. asking the host to pass on for two players whose links failed; the first one's timer runs already
  const auto start = [&](u32 player, u32 ms) {  // as the library does it
    m.W32(player, m.R32(player) + 1), m.W32(player + 288, m.R32(player + 288) | 0x00200000);
    call(sub_827A1618, player + 96, 0xFFFFFFFF, ms);
  };
  const auto setUp = [&] {
    m.W32(kTimers + 4, kTimers + 16), m.W32(kTimers + 16 + 4, kTimers + 32), m.W32(kTimers + 32 + 4, kTimers + 48);
    m.W32(kTimers + 48, kList);
    m.W32(kList, kList), m.W32(kList + 4, kList);
    const u32 list = kSession + 208;
    m.W32(list, kHost + 4), m.W32(kHost + 4, kLost + 4), m.W32(kLost + 4, kOther + 4), m.W32(kOther + 4, list);
    m.W32(kSession + 200, 2), m.W32(kSession + 396, 0x20000000), m.W32(kSession + 324, 0);
    for (u32 p : {kHost, kLost, kOther}) {
      m.W32(p, 4), m.W32(p + 232, 0), m.W32(p + 96, kTimers + 16), m.W32(p + 100, p + 100), m.W32(p + 104, p + 100);
      m.W32(p + 108, 0), m.W32(p + 172, 0), m.W32(p + 192, 0), m.W32(p + 288, 0xE0008000);
    }
    m.W32(kHost + 288, 0x40000000), m.W32(kHost + 184, kPassedOn);
    m.W32(kMessage, 0), m.W32(kMessage + 4, 2);
  };
  const auto timers = [&] {  // the running timers' players, 9 at most
    std::vector<u32> v;
    for (u32 e = m.R32(kList); e != kList && v.size() < 9; e = m.R32(e)) v.push_back(e - 100);
    return v;
  };
  const auto passOn = [&] { return call(gen_sub_82799F38, kSession); };
  setUp();
  start(kLost, 10000);
  EXPECT(timers() == Events{kLost} && m.R32(kLost) == 5, "the timer runs");
  m.W32(kOther + 288, 0x40000000);
  g_started = false;
  EXPECT(passOn() == 0 && timers().size() == 9, "original: the list is a ring");
  g_started = true;

  setUp();
  start(kLost, 10000);
  m.W32(kOther + 288, 0x40000000);
  EXPECT(passOn() == 0 && timers() == Events{kLost}, "one player: %zu", timers().size());
  if (g_fail) return std::puts("FAIL: the rest would never end"), 1;  // (the next start into a ring)

  setUp();
  start(kLost, 10000);
  g_now = 3000;
  EXPECT(passOn() == 0 && timers() == (Events{kLost, kOther}), "both run, once: %zu", timers().size());
  EXPECT(m.R32(kLost) == 5 && m.R32(kOther) == 5, "one reference for each: %u %u", m.R32(kLost), m.R32(kOther));
  EXPECT(m.R32(kLost + 132) == 23000 && m.R32(kOther + 132) == 23000, "20 s from now");
  EXPECT(m.R32(kLost + 288) == 0xE0200000 && m.R32(kLost + 232) == kHost, "flags %08X", m.R32(kLost + 288));

  // a timer of a player whose link didn't fail goes on
  setUp();
  m.W32(kLost + 288, 0xE0000000);
  start(kLost, 10000);
  passOn();
  EXPECT(timers() == (Events{kLost, kOther}) && m.R32(kLost + 132) == 13000 && m.R32(kLost) == 5, "left alone");

  // the host passes on for one already: its players' timers start in the first loop; and sub_8279DC90's start
  setUp();
  m.W32(kLost + 288, 0xE0000000), m.W32(kOther + 288, 0x40000000), m.W32(kHost + 172, 1);
  m.W32(kHost + 192, 1), m.W32(kPassedOn, kLost), m.W32(kSession + 208, kHost + 4);
  start(kLost, 10000);
  passOn();
  EXPECT(timers() == Events{kLost} && m.R32(kLost) == 5 && m.R32(kLost + 132) == 23000, "the first loop");
  for (int k = 0; k < 2; ++k) {
    m.W32(kLost, m.R32(kLost) + 1);
    call(sub_827A1618, kLost + 96, 0xFFFFFFFF, 30000, 0, 0x8279DEB0);
    EXPECT(timers() == Events{kLost} && m.R32(kLost) == 5 && m.R32(kLost + 132) == 33000, "the answer's start");
  }
  // the timer is due and waits for its event in the expiry's own list (its +12 is 0): left there, no reference more
  constexpr u32 kDue = kList + 16;
  for (u32 lr : {0x8279A0FCu, 0x8279A29Cu, 0x8279DEB0u}) {
    setUp();
    start(kLost, 10000);
    m.W32(kLost + 108, 0), m.W32(kLost + 100, kDue), m.W32(kLost + 104, kDue);
    m.W32(kDue, kLost + 100), m.W32(kDue + 4, kLost + 100), m.W32(kList, kList), m.W32(kList + 4, kList);
    m.W32(kLost, m.R32(kLost) + 1);
    call(sub_827A1618, kLost + 96, 0xFFFFFFFF, 20000, 0, lr);
    EXPECT(timers().empty() && m.R32(kDue) == kLost + 100 && m.R32(kLost + 100) == kDue && m.R32(kLost) == 5, "due");
  }

  // ---- 3. a message comes from a player: what the game gets of it (0: nothing)
  constexpr u32 kEvent = kLink + 1100, kOut = 0x40007000, kLinks = 0x40008000;
  g_started = true;
  const auto message = [&](u32 flags, u32 how = 3, PPCFunc* f = sub_8279F350) {  // how: 1 it must arrive
    g_back.clear(), g_dropped = 0;
    m.W32(kSession + 148, 1), m.W32(kSession + 156, 2), m.W32(kSession + 168, kLinks), m.W32(kSession + 396, 0);
    m.W32(kLost + 72, kLink), m.W32(kLost + 204, 0), m.W32(kLost + 216, 0), m.W32(kLost + 288, flags);
    m.W32(kEvent + 12, kLost), m.W32(kEvent + 16, 0x00FDFFFE), m.W32(kEvent + 36, how), m.W32(kOut, 0);
    call(f, kSession, kEvent, kOut);
    return m.R32(kOut);
  };
  const auto next = [&](u32 links = kLinks) {  // the next event of the links
    m.W32(kOut + 4, 0);
    call(sub_827A51A0, links, 0, kOut + 4);
    return m.R32(kOut + 4);
  };
  EXPECT(message(0xC0000000, 3, gen_sub_8279F350) == 0 && g_dropped == 0x807A1002 && g_back == Events{kEvent},
         "original: the player is dropped");
  EXPECT(message(0x40000000) == kSession + 236 && g_back.empty() && next() == 0, "a confirmed player's: to the game");

  EXPECT(message(0xC0000000) == 0 && g_dropped == 0 && g_back.empty(), "kept");
  EXPECT(next() == 0, "it waits while the player isn't confirmed");
  m.W32(kLost + 288, 0x50000000);
  EXPECT(next(kLinks + 4) == 0, "another session's links");
  EXPECT(next() == kEvent && next() == 0, "confirmed: the next event, once");
  EXPECT(message(0x40000000) == kSession + 236, "and it goes to the game");

  for (u32 gone : {0x02000000u, 0x01000000u, 0x04000000u, 0x00800000u}) {
    message(0xC0000000);
    m.W32(kLost + 288, 0xC0000000 | gone);
    EXPECT(next() == kEvent, "the player is lost (%08X)", gone);
    message(0xC0000000 | gone);
    EXPECT(g_back == Events{kEvent} && next() == 0, "and the original gives it back");
  }
  message(0xC0000000);
  m.W32(kSession + 148, 2);
  EXPECT(next() == kEvent, "this PC leaves the session");

  message(0xC0000000);
  g_events.clear();
  call(sub_827A5210, kLink2);
  EXPECT(g_back.empty(), "another link's release");
  call(sub_827A5210, kLink);
  EXPECT(g_back == Events{kEvent} && g_events == (Events{kLink2, kLink}), "the link is released: given back first");
  m.W32(kLost + 288, 0x40000000);
  EXPECT(next() == 0, "and forgotten");

  message(0xC0000000);  // kept, and a link that still has to bring its events; then the title starts again
  lost();
  online::game::netlib::NewLaunch();
  g_events.clear(), g_back.clear();
  m.W32(kLost + 288, 0x40000000);
  EXPECT(next() == 0, "a new launch: the kept message is forgotten");
  call(sub_827A5210, kLink);
  EXPECT(g_back.empty() && g_events == Events{kLink}, "and so is the link that waited");

  EXPECT(message(0xC0000000, 2) == 0 && g_dropped == 0 && g_back == Events{kEvent}, "one that may get lost: as before");
  message(0xE0000000);
  EXPECT(g_dropped == 0x807A100A, "a player this PC hasn't met: as before");
  g_started = false;
  message(0xC0000000);
  EXPECT(g_dropped == 0x807A1002 && next() == 0, "offline: the original");

  // ---- the running operations (joins and leaves), as sub_827A5CE8 makes them
  constexpr u32 kOp = 0x40009000, kOldAdd = kOp, kOwnAdd = kOp + 0x200, kThird = kOp + 0x400, kPlayers = kOp + 0x800;
  constexpr u32 kAddress = 0x40007100, kRunning = kOperations + 28, kAsks = 0x8279A4F8;
  const auto operation = [&](u32 op, u32 number, u32 player, std::vector<u32> answers, u32 by = 0x201, u32 kind = 1) {
    m.W32(op, 1), m.W32(op + 20, by), m.W32(op + 24, 0x201), m.W32(op + 36, number), m.W32(op + 40, static_cast<u32>(answers.size()));
    m.W32(op + 44, static_cast<u32>(answers.size()) - 1), m.W32(op + 48, 0), m.W32(op + 52, player);
    m.base()[op + 56] = static_cast<uint8_t>(kind);
    for (u32 k = 0; k < 38; ++k) m.base()[op + 57 + k] = m.base()[kAddress + k];
    m.W32(op + 104, 0x12121212), m.W32(op + 108, 0);
    for (u32 k = 0; k < answers.size(); ++k) m.W32(op + 112 + 4 * k, answers[k]);
    call(gen_sub_827A31A8, kOperations, op, 0);  // into the list
  };
  const auto none = [&] {
    m.W32(kRunning, kRunning), m.W32(kRunning + 4, kRunning), m.W32(kOperations + 44, 0), m.W32(kOperations + 92, 0);
    m.W32(kOperations + 16, 0x201), m.W32(kOperations, 0x40007200), m.W32(0x40007200 + 8, kAsks);
    m.W32(kOperations + 52, kTimers + 16), m.W32(kOperations + 56, kOperations + 56), m.W32(kOperations + 60, kOperations + 56);
    m.W32(kOperations + 64, 0), m.W32(kList, kList), m.W32(kList + 4, kList);
    for (u32 k = 0; k < 38; ++k) m.base()[kAddress + k] = static_cast<uint8_t>(k + 1);
  };
  m.Map(0x828EF000, 0x1000);
  m.W32(0x828EF4F8, 120000);

  // ---- 4. a player's link ended before its add was made: which add is this player's?
  const auto search = [&](u32 player, u32 lr = 0x8279B8EC, PPCFunc* f = sub_827A2D98, u32 kind = 1) {
    PPCContext c{};
    c.r1.u64 = kStack, c.msr = 0x8000, c.lr = lr;
    c.r3.u64 = kOperations, c.r4.u64 = kind, c.r5.u64 = kAddress, c.r31.u64 = player;
    f(c, m.base());
    return c.r3.u32;
  };
  const auto refs = [&] { return std::vector<u32>{m.R32(kOldAdd), m.R32(kOwnAdd)}; };
  g_started = true;
  none();
  operation(kOldAdd, 5, kOther, {0, 0x34343434});
  EXPECT(search(kLost, 0x8279B8EC, gen_sub_827A2D98) == kOldAdd, "original: the add of the same PC's older player");
  none(), operation(kOldAdd, 5, kOther, {0, 0x34343434}), m.W32(kOwnAdd, 1);
  EXPECT(search(kLost) == 0 && refs() == (std::vector<u32>{1, 1}), "not this player's: none, and no reference stays");
  EXPECT(search(kLost, 0x8279B8EC - 4) == kOldAdd && m.R32(kOldAdd) == 2, "another caller: as before");
  EXPECT(search(kOther) == kOldAdd && m.R32(kOldAdd) == 3, "the older player's own");
  m.W32(kOldAdd, 1), operation(kOwnAdd, 6, kLost, {0, 0x34343434});
  EXPECT(search(kLost) == kOwnAdd && refs() == (std::vector<u32>{1, 2}), "its own behind the older one");
  m.W32(kOwnAdd + 52, 0), m.W32(kOwnAdd, 1);
  EXPECT(search(kLost) == kOwnAdd && refs() == (std::vector<u32>{1, 2}), "one that has no player yet");
  m.base()[kOwnAdd + 57 + 37] ^= 1;
  EXPECT(search(kLost) == 0 && refs() == (std::vector<u32>{1, 2}), "another address");
  m.base()[kOwnAdd + 57 + 37] ^= 1, m.base()[kOwnAdd + 56] = 3;
  EXPECT(search(kLost) == 0, "another kind");
  g_started = false;
  EXPECT(search(kLost) == kOldAdd, "offline: the original");
  g_started = true;

  // ---- 5. the clock of the running operations: 120 s for the first one
  const auto clock = [&]() -> u32 {  // when it runs out; 0: it doesn't run
    u32 n = 0;
    for (u32 e = m.R32(kList); e != kList && ++n < 9; e = m.R32(e))
      if (e == kOperations + 56) return m.R32(kOperations + 52 + 36);
    return 0;
  };
  const auto two = [&] {
    none();
    g_now = 10000;
    operation(kOldAdd, 5, kOther, {0, 0x34343434});
    g_now = 20000;
    operation(kOwnAdd, 6, kLost, {0, 0x34343434}), operation(kThird, 7, kHost, {0, 0x34343434});
    g_now = 100000;
  };
  two();
  EXPECT(clock() == 130000, "it starts with the first: %u", clock());
  call(gen_sub_827A32E0, kOperations, kOldAdd);
  EXPECT(clock() == 130000, "original: the next one has only what is left: %u", clock());
  two();
  call(sub_827A32E0, kOperations, kOwnAdd);
  EXPECT(clock() == 130000, "one behind the first is done: it goes on");
  call(sub_827A32E0, kOperations, kOldAdd);
  EXPECT(clock() == 220000, "the first is done: the next one gets its full time: %u", clock());
  call(sub_827A32E0, kOperations, kThird);
  EXPECT(clock() == 0 && !(m.R32(kOperations + 92) & 0x10000000), "the last one: it stops");
  two();
  m.W32(kOperations + 64, 0), m.W32(kOperations + 56, kDue), m.W32(kOperations + 60, kDue);  // due: in the expiry's list
  m.W32(kDue, kOperations + 56), m.W32(kDue + 4, kOperations + 56), m.W32(kList, kList), m.W32(kList + 4, kList);
  call(sub_827A32E0, kOperations, kOldAdd);
  EXPECT(clock() == 0 && m.R32(kDue) == kOperations + 56, "due already: left to its event");
  g_started = false;
  two();
  call(sub_827A32E0, kOperations, kOldAdd);
  EXPECT(clock() == 130000, "offline: the original");
  g_started = true;

  // ---- 6. the new host goes through what the old one (0x100) began: a join without the newcomer's answer, and one that
  // all have answered, which is decided on the way
  gen_harness::g_resolve = [](u32 f) -> PPCFunc* { return f == kAsks ? sub_8279A4F8 : nullptr; };
  const auto goThrough = [&](PPCFunc* f) {
    none();
    operation(kOldAdd, 5, kLost, {0, 0, 0, 0x12121212, 0x12121212}, 0x100);
    operation(kOwnAdd, 6, kOther, {0, 0, 0}, 0x100);
    g_decided = kOwnAdd, g_asked.clear();
    EXPECT(call(f, kOperations, kPlayers) == 0, "it goes on");
  };
  const u32 place = kOldAdd + 4 * (5 + 28);  // the players' places behind the 5 answers
  g_started = false;
  goThrough(sub_827A4B18);
  const std::vector<u32> asked = g_asked;
  if (asked.size() != 4) return std::puts("FAIL: not asked twice"), 1;
  EXPECT(asked[0] == asked[2] && asked[1] == asked[3], "original: asked twice (%zu)", asked.size());
  EXPECT(m.R32(kOldAdd) == 3 && m.R32(kOldAdd + 48) == 2, "original: a reference each time (%u)", m.R32(kOldAdd));
  EXPECT(asked.size() > 1 && asked[1] == asked[0] + 4 && asked[0] > place, "the places in order");
  g_started = true;
  goThrough(sub_827A4B18);
  EXPECT(g_asked == std::vector<u32>(asked.begin(), asked.begin() + 2), "asked once (%zu)", g_asked.size());
  EXPECT(m.R32(kOldAdd) == 2 && m.R32(kOldAdd + 48) == 2, "one reference for the questions (%u)", m.R32(kOldAdd));
  goThrough(sub_827A4B18);
  EXPECT(g_asked.size() == 2, "another host change asks again");
  // (an operation begun on the way, at the address of one that was asked about and is gone: another one)
  static u32 s_place;
  s_place = asked[0];
  static int s_questions;
  g_decided = 0;
  gen_harness::g_resolve = [](u32 f) -> PPCFunc* {
    if (f != kAsks) return nullptr;
    return [](PPCContext& ctx, uint8_t* base) {
      if (s_questions++ == 0) {  // (in the first question of the walk)
        for (int k = 0; k < 3; ++k) {  // (asked in the walk; the new one asks for itself; the walk comes to it)
          PPCContext c = ctx;
          c.lr = k == 1 ? 0x827A3BE0 : 0x827A4CE8, c.r4.u64 = kThird, c.r5.u64 = s_place + (k == 2 ? 4 : 0);
          sub_8279A4F8(c, base);
        }
      }
      sub_8279A4F8(ctx, base);
    };
  };
  none(), g_asked.clear(), m.W32(kThird, 5);
  operation(kOldAdd, 5, kLost, {0, 0, 0, 0x12121212, 0x12121212}, 0x100);
  call(sub_827A4B18, kOperations, kPlayers);
  EXPECT(g_asked.size() == 4 && m.R32(kThird) == 4, "asked, held back once, and the new one's own question (%zu, %u)", g_asked.size(), m.R32(kThird));
  gen_harness::g_resolve = [](u32 f) -> PPCFunc* { return f == kAsks ? sub_8279A4F8 : nullptr; };
  g_asked.clear();
  for (int k = 0; k < 2; ++k) call(sub_8279A4F8, kOperations, kOldAdd, asked[0], 1, 0x827A4CE8);
  EXPECT(g_asked.size() == 2, "outside of it nothing is held back");

  // ---- 3 again: a newcomer whose join the old host began
  for (u32 list : {kRunning, kOperations + 36}) {
    none();
    m.W32(kSession + 24, 0x201), m.W32(kSession + 28, 0x201), m.W32(kOperations + 36, kOperations + 36), m.W32(kOperations + 40, kOperations + 36);
    operation(kOldAdd, 5, kLost, {0, 0x12121212}, 0x100);
    if (list != kRunning) {
      m.W32(kRunning, kRunning), m.W32(kRunning + 4, kRunning), m.W32(list, kOldAdd + 4), m.W32(list + 4, kOldAdd + 4);
      m.W32(kOldAdd + 4, list), m.W32(kOldAdd + 8, list);
    }
    message(0xC0000000);
    EXPECT(g_dropped == 0x807A1002 && g_back == Events{kEvent}, "the old host's newcomer: not kept, its later words count");
    m.W32(kSession + 28, 0x100);
    message(0xC0000000);
    EXPECT(g_dropped == 0 && g_back.empty() && next() == 0, "a member keeps the message of the host's newcomer");
    call(sub_827A5210, kLink);  // (its link ends: forgotten)
    m.W32(kSession + 28, 0x402);
    message(0xC0000000);
    EXPECT(g_dropped == 0 && next() == 0, "also when another member is the host by now");
    call(sub_827A5210, kLink);  // (its link ends: forgotten)
    m.W32(kSession + 28, 0x201), m.W32(kOldAdd + 20, 0x201);
    message(0xC0000000);
    EXPECT(g_dropped == 0 && g_back.empty(), "this host's own newcomer: kept");
    m.W32(kOldAdd + 20, 0x100);
    EXPECT(next() == kEvent && next() == 0, "a kept one comes out when the join turns out to be the old host's");
  }
  std::printf("%s: the network library's six faults (%d failures)\n", g_fail ? "FAIL" : "PASS", g_fail);
  return g_fail ? 1 : 0;
}
