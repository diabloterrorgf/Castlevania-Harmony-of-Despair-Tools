// OpenHoD online: the game's virtual sockets (gamesock.cpp itself, over the small stand-ins of stub_sdk/ and a fake
// vnet). Run by src/online/tests/run_tests.cmd.
//
// B-fork-join-hold-always-times-out: a member's frames reach the game as they arrive, also before the game has joined
// that member (XSessionJoinRemote): the message that makes the game join it is in those frames.
#include <cstdio>
#include <cstring>
#include <functional>
#include <map>
#include <string>
#include <vector>

#include "../game/gamesock.cpp"

static int g_failures = 0;
#define CHECK(cond)                                                       \
  do {                                                                    \
    if (!(cond)) {                                                        \
      std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond);         \
      ++g_failures;                                                       \
    }                                                                     \
  } while (0)

// ---- The fake vnet: the listeners gamesock set, called by hand. ----
static std::map<uint16_t, online::vnet::Handler> g_listeners;
namespace online::vnet {
bool Started() { return true; }
uint32_t SelfAddress() { return 0x0A000001; }
void Listen(uint16_t port, Handler handler) { g_listeners[port] = std::move(handler); }
void Unlisten(uint16_t port) { g_listeners.erase(port); }
bool Send(uint32_t, uint16_t, uint16_t, const void*, size_t) { return true; }
void SetTickHook(std::function<void()>) {}
}  // namespace online::vnet

using namespace online::game::gamesock;
using Bytes = std::vector<uint8_t>;

constexpr uint32_t kSockaddr = 0x100, kBuf = 0x1000, kWsaBuf = 0x200, kOverlapped = 0x300, kFlags = 0x400,
                   kFrom = 0x500, kFromLen = 0x600, kBytes = 0x700;
constexpr uint32_t kMember = 0x0A3C747D;

// A frame of the game's transport: u16 size - 2, the type byte (bit 7: data; 2 connect, 7 ack only), then the rest.
static Bytes Frame(uint8_t type, uint8_t sequence, uint8_t payload) {
  return {0, 5, type, sequence, 0, 0, payload};
}

static u32 OpenBound(uint16_t port) {
  const u32 s = SocketHook(0, 2, 2, 254);
  auto* a = G<GuestSockaddrIn>(kSockaddr);
  std::memset(a, 0, sizeof(*a));
  a->port[0] = uint8_t(port >> 8);
  a->port[1] = uint8_t(port);
  CHECK(BindHook(0, s, kSockaddr, 16) == 0);
  return s;
}

// The game's own way to read: one overlapped receive per socket, posted again after each datagram.
static void Post(u32 s) {
  auto* b = G<GuestWsaBuf>(kWsaBuf);
  b->len = 2048u;
  b->buf = kBuf;
  WSARecvFromHook(0, s, kWsaBuf, 1, kBytes, kFlags, kFrom, kFromLen, kOverlapped, 0);
}
static bool Take(u32 s, Bytes* out) {
  auto* ov = G<GuestOverlapped>(kOverlapped);
  if (uint32_t(ov->internal) == kStatusPending) return false;
  const uint32_t n = ov->internal_high;
  out->assign(G<uint8_t>(kBuf), G<uint8_t>(kBuf) + n);
  Post(s);
  return true;
}

int main() {
  const u32 s = OpenBound(1000);
  CHECK(g_listeners.count(1000) == 1);
  Post(s);
  auto arrive = [](const Bytes& f) { g_listeners[1000](kMember, 1000, f.data(), f.size()); };

  // A new member's first frames, as they come on the wire: connect, then data. The first data frame carries the
  // message that makes the game join the member, so each one has to be there at once, in order and once.
  const Bytes wire[] = {Frame(2, 0, 0), Frame(0xC0, 0x31, 1), Frame(0xC0, 0x32, 2), Frame(0x83, 0xFF, 3),
                        Frame(7, 0, 0), Frame(0xF0, 0x00, 4)};
  for (const Bytes& f : wire) {
    Bytes got;
    arrive(f);
    CHECK(Take(s, &got) && got == f);
    CHECK(!Take(s, &got));
  }

  // Frames that come while the game is not reading wait in the inbox and keep their order.
  for (uint8_t i = 1; i <= 20; ++i) arrive(Frame(0xC0, i, i));
  for (uint8_t i = 1; i <= 20; ++i) {
    Bytes got;
    CHECK(Take(s, &got) && got == Frame(0xC0, i, i));
  }
  Bytes none;
  CHECK(!Take(s, &none));
  {  // A packet longer than any UDP packet is never kept (a socket of its own: nothing is posted there)
    const u32 idle = OpenBound(2000);
    for (const size_t size : {size_t{65507}, size_t{65508}}) {
      const Bytes f(size, 1);
      g_listeners[2000](kMember, 1000, f.data(), f.size());
      CHECK(g_table.at(idle).inbox.size() == 1);
    }
    CHECK(CloseSocketHook(0, idle) == 0);
  }

  // B-fork-receive-flags-late: the game's network library passes a variable on its stack as lpFlags. When the receive
  // completes later, on the pump thread, that place belongs to another function (seen: the saved register that holds a
  // joining player's event). Nothing is written there after the call; WSAGetOverlappedResult gives the flags.
  {
    constexpr uint32_t kSaved = 0x40001490, kFlagsAfter = 0x800;
    auto* flags = G<rex::be_u32>(kFlags);
    auto* after = G<rex::be_u32>(kFlagsAfter);
    CHECK(uint32_t(G<GuestOverlapped>(kOverlapped)->internal) == kStatusPending);  // (posted by the last Take)
    *flags = kSaved;
    *after = kSaved;
    const Bytes f = Frame(0xC0, 1, 1);
    arrive(f);
    CHECK(uint32_t(*flags) == kSaved);
    CHECK(WSAGetOverlappedResultHook(0, s, kOverlapped, kBytes, 0, kFlagsAfter) == 1);
    CHECK(uint32_t(*after) == 0 && uint32_t(*G<rex::be_u32>(kBytes)) == f.size());
    // One that finds its datagram waiting is done within the call, and has written the flags when it returns.
    arrive(f);
    *flags = kSaved;
    Post(s);
    CHECK(uint32_t(G<GuestOverlapped>(kOverlapped)->internal) == 0 && uint32_t(*flags) == 0);
    Post(s);
  }

  CHECK(CloseSocketHook(0, s) == 0 && g_listeners.empty());

  // The title ends with a receive posted (it closes nothing), and the SDK's "Restart" launches it again in this process:
  // the old receive never writes into the new run's memory, and the port can be bound again.
  {
    const u32 old = OpenBound(1000);
    Post(old);
    const auto deliver = g_listeners[1000];  // (a datagram on its way on the pump thread as the title ends)
    TitleEnded();
    CHECK(g_listeners.empty());
    std::memset(G<uint8_t>(kBuf), 0xAB, 64);
    std::memset(G<uint8_t>(kOverlapped), 0xAB, sizeof(GuestOverlapped));
    const Bytes f = Frame(0xC0, 1, 1);
    deliver(kMember, 1000, f.data(), f.size());
    CHECK(G<uint8_t>(kBuf)[0] == 0xAB && G<uint8_t>(kOverlapped)[0] == 0xAB);
    CHECK(SocketHook(0, 2, 2, 254) == ~0u);  // (nothing new for a title that is ending)
    TitleLaunches();
    const u32 now = OpenBound(1000);
    Post(now);
    Bytes got;
    g_listeners[1000](kMember, 1000, f.data(), f.size());
    CHECK(Take(now, &got) && got == f);
    CHECK(CloseSocketHook(0, now) == 0);
  }

  // B-fork-online-restart-stale: the title ended with its socket open and a receive posted, and starts again in this
  // process (Exit Game, "Restart"). The new title binds the same port, and nothing goes to the old one's memory.
  const u32 old = OpenBound(1000);
  Post(old);
  NewLaunch();
  CHECK(g_listeners.empty());
  std::memset(G<uint8_t>(kBuf), 0xEE, 16);
  const u32 fresh = OpenBound(1000);
  CHECK(fresh != old && g_listeners.count(1000) == 1);
  arrive(wire[1]);
  CHECK(*G<uint8_t>(kBuf) == 0xEE);  // (no receive posted yet: it waits in the new socket's inbox)
  Post(fresh);
  Bytes got;
  CHECK(Take(fresh, &got) && got == wire[1]);
  CHECK(CloseSocketHook(0, fresh) == 0 && g_listeners.empty());

  if (g_failures) {
    std::printf("test_gamesock: %d failure(s)\n", g_failures);
    return 1;
  }
  std::printf("test_gamesock: all passed\n");
  return 0;
}
