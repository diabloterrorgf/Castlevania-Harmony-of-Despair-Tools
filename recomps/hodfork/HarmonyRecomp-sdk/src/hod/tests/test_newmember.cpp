// openhod: a new member's first messages wait until the host has confirmed it (src/online/game/newmember_game.cpp,
// B-fork-newmember-early-message). The hook turns on the network library's own option before a session is made; the
// library's link code (copies of the original) then keeps what comes after the introduction, in order, until it is let go.
#include "gen_harness.h"

// what the copies call (defined below)
#define CALLS(X)                                                                                                     \
  X(__savegprlr_23) X(__restgprlr_23) X(__savegprlr_27) X(__restgprlr_27) X(__imp__RtlEnterCriticalSection)          \
  X(__imp__RtlLeaveCriticalSection) X(rexshim_memcpy) X(sub_827A52B0) X(sub_827A6410) X(sub_827AC298) X(sub_827B47E0) \
  X(sub_827A85A8) X(sub_827A9960) X(sub_827A9AB8) X(sub_827ABAC0) X(sub_827B1E38) X(sub_827B1E88) X(sub_827B30B0)    \
  X(sub_82792E38) X(sub_82799450) X(sub_827B3400) X(sub_827B3650) X(sub_827B3668) X(sub_827B3680) X(sub_827B37E8) X(sub_827B3838) X(sub_827B3FB0)
#define DECLARE(name) extern "C" REX_FUNC(name);
CALLS(DECLARE)

#include "gen/newmember.inc"

static bool g_started = false;
namespace online::vnet {
bool Started() { return g_started; }
}  // namespace online::vnet
namespace online::memberlost {
void SessionMade() {}
}  // namespace online::memberlost

namespace {
constexpr u32 kOption = 0x82919F94;  // what the session's constructor (sub_82795F78) copies
constexpr u32 kLink = 0x40000000, kPlayer = 0x40002000, kMessages = 0x40003000, kOut = 0x40004000, kStack = 0x40010000;
constexpr u32 kReceived = kLink + 616;  // how many received messages wait in the link
std::vector<u32> g_received;            // ... and which (the fake of sub_827A9960 takes the first)
int g_sessions = 0, g_resumed = 0;
u32 g_option_at_session = 0;
u64 g_args = 0;
}  // namespace

#define FAKE(name) extern "C" REX_FUNC(name)
FAKE(__savegprlr_23) { gen___savegprlr_23(ctx, base); }
FAKE(__restgprlr_23) { gen___restgprlr_23(ctx, base); }
FAKE(__savegprlr_27) { gen___savegprlr_27(ctx, base); }
FAKE(__restgprlr_27) { gen___restgprlr_27(ctx, base); }
FAKE(__imp__RtlEnterCriticalSection) {}
FAKE(__imp__RtlLeaveCriticalSection) {}
FAKE(sub_827940C8) { gen_sub_827940C8(ctx, base); }
FAKE(sub_827A52B0) {  // set an option of a link: (link, peer, option, value's address, size)
  gen_sub_827ADC00(ctx, base);
}
FAKE(__imp__sub_82792E38) { gen_sub_82792E38(ctx, base); }
constexpr u32 kSession = 0x40006000;
u32 g_new_host = 0;
FAKE(__imp__sub_82799450) {  // the host is lost: who is the next one?
  REX_STORE_U32(kSession + 28, g_new_host);
  ctx.r3.u64 = 0x1234;
}
FAKE(sub_827A6410) {}
FAKE(sub_827AC298) { ++g_resumed; }                 // "look again whether there is something to hand out"
FAKE(sub_827A9960) {  // takes the first received message off the list; gives its address + 32
  ctx.r3.u64 = g_received.front() + 32;
  g_received.erase(g_received.begin());
  REX_STORE_U32(kReceived, static_cast<u32>(g_received.size()));
}
FAKE(sub_827B30B0) { ctx.r3.u64 = 1; }              // the message is complete
FAKE(__imp__sub_8279D800) {
  ++g_sessions;
  g_option_at_session = REX_LOAD_U32(kOption);
  g_args = ctx.r3.u64 ^ ctx.r4.u64 << 8 ^ ctx.r5.u64 << 16 ^ ctx.r10.u64 << 24 ^ ctx.r1.u64 << 32;
}
// not reached here
#define NOT_REACHED(name) \
  FAKE(name) { std::printf("FAIL: %s called\n", #name); std::abort(); }
NOT_REACHED(sub_827A85A8) NOT_REACHED(sub_827B47E0) NOT_REACHED(sub_827A9AB8) NOT_REACHED(sub_827ABAC0)
NOT_REACHED(sub_827B1E38) NOT_REACHED(sub_827B1E88) NOT_REACHED(sub_827B3400)
NOT_REACHED(sub_827B3650) NOT_REACHED(sub_827B3668) NOT_REACHED(sub_827B3680) NOT_REACHED(sub_827B37E8)
NOT_REACHED(sub_827B3838) NOT_REACHED(sub_827B3FB0) NOT_REACHED(rexshim_memcpy)

extern "C" REX_FUNC(sub_8279D800);  // the hook

int main() {
  gen_harness::GuestMem m;
  m.Map(0x82919000, 0x2000);
  m.Map(0x8290E000, 0x2000);
  m.Map(0x82069000, 0x1000);  // the option switch's jump table: read, its value is not used by the copy
  m.Map(kLink, 0x20000);
  uint8_t* b = m.base();
  const auto fresh = [] {
    PPCContext c{};
    c.r1.u64 = kStack;
    c.msr = 0x8000;
    return c;
  };

  // 1. the option is on when a session is made online, and untouched offline; the session's own arguments stay
  const auto make = [&] {
    PPCContext c = fresh();
    c.r3.u64 = 1, c.r4.u64 = 2, c.r5.u64 = 3, c.r10.u64 = 10;
    sub_8279D800(c, b);
  };
  const u64 args = 1ull ^ 2ull << 8 ^ 3ull << 16 ^ 10ull << 24 ^ u64(kStack) << 32;
  make();
  EXPECT(g_sessions == 1 && g_option_at_session == 0 && g_args == args, "offline: option %u", g_option_at_session);
  g_started = true;
  make();
  EXPECT(g_sessions == 2 && g_option_at_session == 1 && g_args == args, "online: option %u", g_option_at_session);

  // 2. what the library does with it, on its own code: an introduction and a message right behind it are in the link
  const auto message = [](u32 i) { return kMessages + 0x100 * i; };
  const auto push = [&](u32 msg) {
    g_received.push_back(msg);
    m.W32(kReceived, static_cast<u32>(g_received.size()));
  };
  m.W32(kLink + 516, kLink + 516), m.W32(kLink + 520, kLink + 516);  // nothing sent waits for its end
  m.W32(kLink + 8, 1), m.W32(kLink + 20, 1);  // connected
  m.W32(kPlayer + 72, kLink);
  const auto take = [&]() -> u32 {  // the next message the link hands out, 0 for none
    PPCContext c = fresh();
    c.r3.u64 = kLink, c.r4.u64 = kOut;
    gen_sub_827ABFF0(c, b);
    return m.R32(kOut) ? m.R32(kLink + 1176) : 0;
  };
  const auto pause = [&](u32 on) {  // (sub_8279E5F0 after the introduction: 1; sub_8279D4B8 at the host's commit: 0)
    PPCContext c = fresh();
    c.r4.u64 = kPlayer, c.r5.u64 = on;
    gen_sub_82792E38(c, b);
  };
  push(message(0));
  push(message(1));
  EXPECT(take() == message(0), "the introduction comes out");
  pause(1);
  EXPECT(take() == 0, "the message behind it waits");
  push(message(2));
  EXPECT(take() == 0, "so does a later one");
  pause(0);
  EXPECT(g_resumed == 1, "the commit makes the link look again (%d)", g_resumed);
  EXPECT(take() == message(1) && take() == message(2) && take() == 0, "then both come out, in order");

  // 3. the host goes while this newcomer is half joined (B-fork-netlib-host-change-waits)
  constexpr u32 kPlayers = kSession + 208, kSecond = 0x40002400, kLink2 = 0x40008000;
  const auto paused = [&](u32 player = kPlayer) { return (m.R32(player + 288) & 0x00080000) != 0; };
  const auto ask = [&](u32 on) {  // the library's pause, through the hook
    PPCContext c = fresh();
    c.r3.u64 = kSession, c.r4.u64 = kPlayer, c.r5.u64 = on;
    sub_82792E38(c, b);
    return c.r3.u32;
  };
  const auto hostLost = [&](u32 next) {
    m.W32(kSession + 24, 0x201), m.W32(kSession + 28, 0x100), g_new_host = next;
    PPCContext c = fresh();
    c.r3.u64 = kSession;
    sub_82799450(c, b);
    EXPECT(c.r3.u32 == 0x1234, "its result stays");
  };
  m.W32(kPlayers, kPlayer + 4), m.W32(kPlayer + 4, kSecond + 4), m.W32(kSecond + 4, kPlayers);
  m.W32(kSecond + 72, kLink2), m.W32(kSecond + 288, 0x40000000);
  m.W32(kSession + 24, 0x201), m.W32(kSession + 28, 0x100);
  ask(1);
  push(message(3));
  EXPECT(paused() && take() == 0, "a member pauses a newcomer's link");
  hostLost(0x402);
  EXPECT(paused() && take() == 0, "another member is the next host: it stays so");
  g_started = false;
  hostLost(0x201);
  EXPECT(paused(), "offline: the original");
  g_started = true;
  hostLost(0x201);
  EXPECT(!paused() && take() == message(3), "this PC is the next host: it hears the newcomer");
  EXPECT(m.R32(kSecond + 288) == 0x40000000, "the others stay as they are");
  EXPECT(ask(1) == 0 && !paused(), "a host pauses none");
  m.W32(kSession + 24, 0), m.W32(kSession + 28, 0);
  ask(1);
  EXPECT(paused(), "a PC without an id isn't the host");
  std::printf("%s: new member (%d failures)\n", g_fail ? "FAIL" : "PASS", g_fail);
  return g_fail ? 1 : 0;
}
