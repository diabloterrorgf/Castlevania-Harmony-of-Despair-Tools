// OpenHoD online: the router's port (portmap.h, upnp.h) against a stand-in router on 127.0.0.1. Nothing is sent to a real one: every
// question goes to the stand-in's own port, and UPnP is a stand-in, too.
#include <atomic>
#include <chrono>
#include <cstdio>
#include <cstring>
#include <map>
#include <mutex>
#include <string>
#include <thread>
#include <vector>

#include "../game/test_gateway.h"
#include "../game/upnp.h"

#if defined(_WIN32)
#include <winsock2.h>
#include <ws2tcpip.h>
using Sock = SOCKET;
static void CloseSock(Sock s) { closesocket(s); }
using Size = int;
#else
#include <arpa/inet.h>
#include <netinet/in.h>
#include <poll.h>
#include <sys/socket.h>
#include <unistd.h>
using Sock = int;
static void CloseSock(Sock s) { close(s); }
using Size = socklen_t;
#endif

using namespace online::game;
using namespace online::game::portmap;

static std::atomic<int> g_failures{0}, g_checks{0};
#define CHECK(x) ((x) ? void(++g_checks) : (void(++g_failures), void(std::printf("FAIL %s:%d %s\n", __FILE__, __LINE__, #x))))

static int64_t Ms() {
  return std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::steady_clock::now().time_since_epoch()).count();
}
static void Sleep(int ms) { std::this_thread::sleep_for(std::chrono::milliseconds(ms)); }
template <class F>
static bool Within(int ms, F f) {
  for (const int64_t end = Ms() + ms; Ms() < end; Sleep(5))
    if (f()) return true;
  return f();
}

using Bytes = std::vector<uint8_t>;
static void P16(Bytes& b, uint32_t v) { b.push_back(uint8_t(v >> 8)), b.push_back(uint8_t(v)); }
static void P32(Bytes& b, uint32_t v) { P16(b, v >> 16), P16(b, v & 0xFFFF); }
static uint32_t G16(const uint8_t* p) { return uint32_t(p[0]) << 8 | p[1]; }
static uint32_t G32(const uint8_t* p) { return G16(p) << 16 | G16(p + 2); }

constexpr uint32_t kOutside = 0xCB007107;  // 203.0.113.7

struct Router {
  // what it does (under mu)
  bool pcp = true, pmp = true;      // which it knows; one it doesn't know gets "unsupported version" from the other
  bool silent = false;              // hears all, says nothing
  int pcp_result = 0, pmp_result = 0;
  int delay_ms = 0, drop = 0;       // drop: so many questions get lost
  int cut = 0;                      // answers this many bytes short
  bool bad_nonce = false, other_port = false, stranger = false;
  uint32_t ip = kOutside, lease = 0;  // lease: at most this (0: as asked)
  int shift = 0;                    // outside port = the wish + this
  int64_t born = Ms();              // its clock's zero
  // what stands on it: (P for PCP, N for NAT-PMP) -> outside port; and what it was asked
  std::map<char, uint32_t> table;
  int asked = 0, maps = 0, deletes = 0;
  bool port_zero = false;
  std::string order;                // P, N: made; p, n: deleted
  std::mutex mu;

  Router() {
    s_ = Bind(&port);
    t_ = std::thread([this] { Run(); });
  }
  ~Router() {
    stop_ = true;
    t_.join();
    CloseSock(s_);
  }
  template <class F>
  auto With(F f) {
    std::lock_guard lock(mu);
    return f(*this);
  }
  void Restart() {
    std::lock_guard lock(mu);
    born = Ms(), table.clear();
  }
  uint16_t port = 0;

 private:
  static Sock Bind(uint16_t* port) {
    Sock s = socket(AF_INET, SOCK_DGRAM, 0);
    sockaddr_in a{};
    a.sin_family = AF_INET, a.sin_addr.s_addr = htonl(0x7F000001);
    bind(s, reinterpret_cast<sockaddr*>(&a), sizeof(a));
    Size n = sizeof(a);
    getsockname(s, reinterpret_cast<sockaddr*>(&a), &n);
    if (port) *port = ntohs(a.sin_port);
#if defined(_WIN32)
    DWORD off = 0, got = 0;
    WSAIoctl(s, _WSAIOW(IOC_VENDOR, 12), &off, sizeof(off), nullptr, 0, &got, nullptr, nullptr);  // (no error for a client that is gone)
#endif
    return s;
  }
  Bytes Answer(const uint8_t* q, int n) {
    Bytes a;
    // (a clock of thousands of seconds, so that a restart shows)
    const uint32_t epoch = uint32_t((Ms() - born) / 1000) + (restarted() ? 0 : 5000);
    if (n >= 2 && q[0] == 0) {
      if (!pmp) {  // a PCP router's answer to version 0
        a = {2, uint8_t(q[1] | 0x80), 0, 1};
        P32(a, 0), P32(a, epoch), a.resize(24);
        return a;
      }
      a = {0, uint8_t(q[1] | 0x80)};
      P16(a, uint32_t(pmp_result)), P32(a, epoch);
      if (q[1] == 0) {
        if (!pmp_result) P32(a, ip);
      } else if (n >= 12) {
        const uint32_t inside = G16(q + 4), want = G16(q + 6), secs = G32(q + 8);
        if (!inside) port_zero = true;
        Note('N', secs, want ? want + uint32_t(shift) : 0, pmp_result);
        P16(a, inside + (other_port ? 1 : 0)), P16(a, secs ? want + uint32_t(shift) : 0), P32(a, lease && secs ? lease : secs);
      }
      return a;
    }
    if (n < 60 || q[0] != 2) return a;
    if (!pcp) {
      a = {0, uint8_t(q[1] | 0x80)};
      P16(a, 1), P32(a, epoch);
      return a;
    }
    const uint32_t secs = G32(q + 4), inside = G16(q + 40), want = G16(q + 42);
    if (!inside || q[36] == 0) port_zero = true;
    CHECK(G32(q + 20) == 0x7F000001 && G16(q + 18) == 0xFFFF && q[36] == 17);
    Note('P', secs, want ? want + uint32_t(shift) : 0, pcp_result);
    a = {2, 0x81, 0, uint8_t(pcp_result)};
    P32(a, lease && secs ? lease : secs), P32(a, epoch), a.resize(24);
    a.insert(a.end(), q + 24, q + 36);
    if (bad_nonce) a[30] ^= 1;
    a.insert(a.end(), {17, 0, 0, 0});
    P16(a, inside + (other_port ? 1 : 0)), P16(a, want + uint32_t(shift));
    a.insert(a.end(), 10, 0), P16(a, 0xFFFF), P32(a, ip);
    return a;
  }
  bool restarted() const { return born > first_; }
  void Note(char way, uint32_t secs, uint32_t outside, int result) {
    if (!secs) ++deletes, table.erase(way), order += char(way + 32);
    else if (++maps, !result) table[way] = outside, order += way;
  }
  void Run() {
    while (!stop_) {
      uint8_t q[1200];
      sockaddr_in from{};
      Size len = sizeof(from);
      // (not SO_RCVTIMEO: Windows may lose a message that comes as the wait ends)
#if defined(_WIN32)
      WSAPOLLFD p{s_, POLLRDNORM, 0};
      if (WSAPoll(&p, 1, 20) <= 0) continue;
#else
      pollfd p{s_, POLLIN, 0};
      if (poll(&p, 1, 20) <= 0) continue;
#endif
      const int n = int(recvfrom(s_, reinterpret_cast<char*>(q), sizeof(q), 0, reinterpret_cast<sockaddr*>(&from), &len));
      if (n <= 0) continue;
      Bytes a;
      int wait;
      bool other;
      {
        std::lock_guard lock(mu);
        ++asked;
        if (drop > 0) {
          --drop;
          continue;
        }
        if (silent && !stranger) {
          (void)Answer(q, n);
          continue;
        }
        a = Answer(q, n), wait = delay_ms, other = stranger;
        if (cut) a.resize(a.size() > size_t(cut) ? a.size() - size_t(cut) : 0);
      }
      if (wait) Sleep(wait);
      if (a.empty()) continue;
      const Sock out = other ? Bind(nullptr) : s_;
      sendto(out, reinterpret_cast<const char*>(a.data()), int(a.size()), 0, reinterpret_cast<sockaddr*>(&from), len);
      if (other) CloseSock(out);
    }
  }
  int64_t first_ = born;
  Sock s_;
  std::atomic<bool> stop_{false};
  std::thread t_;
};

static Options For(const Router& r) {
  Options o;
  o.port = 47661;
  o.server_port = r.port;
  o.gateway = [](Gateway* g, std::string*) { return g->ip = 0x7F000001, true; };
  return o;
}

static void Messages() {
  // (only the decision: no test here calls Map() without a stand-in)
  CHECK(WhoIsAsked("") == Asked::kRouter && WhoIsAsked("127.0.0.1:5351") == Asked::kStandIn);
  for (const char* bad : {" ", "127.0.0.1", "192.168.0.1:5351", "localhost:5351", "127.0.0.1:0"}) CHECK(WhoIsAsked(bad) == Asked::kNobody);
  uint8_t nonce[12];
  for (int i = 0; i < 12; ++i) nonce[i] = uint8_t(i + 1);
  // never "all ports"
  CHECK(wire::AskMap(0, 0, 0).empty() && wire::AskPcp(nonce, 1, 0, 0, 0, 0).empty());
  CHECK((wire::AskMap(47661, 47661, 3600) == Bytes{0, 1, 0, 0, 0xBA, 0x2D, 0xBA, 0x2D, 0, 0, 0x0E, 0x10}));
  const Bytes p = wire::AskPcp(nonce, 0xC0A80105, 47661, 47661, 0, 3600);
  CHECK(p.size() == 60 && p[0] == 2 && p[1] == 1 && G32(&p[4]) == 3600 && G32(&p[20]) == 0xC0A80105 && std::memcmp(&p[24], nonce, 12) == 0 &&
        p[36] == 17 && G16(&p[40]) == 47661 && G16(&p[42]) == 47661 && G16(&p[54]) == 0xFFFF);
  // every length of every kind of answer, and a question sent back
  Bytes good = p;
  good[1] = 0x81, good[56] = 203, good[59] = 7;
  using Kind = wire::Answer::Kind;
  CHECK(wire::Read(good.data(), 60, 47661, nonce).kind == Kind::kPcp);
  CHECK(wire::Read(p.data(), 60, 47661, nonce).kind == Kind::kBad);
  CHECK(wire::Read(good.data(), 60, 47662, nonce).kind == Kind::kBad);
  for (size_t n = 0; n < 60; ++n) CHECK(wire::Read(Bytes(good.begin(), good.begin() + n).data(), n, 47661, nonce).kind == Kind::kBad);
  Bytes v6 = good;
  v6[44] = 0x20;
  CHECK(wire::Read(v6.data(), 60, 47661, nonce).kind == Kind::kBad);
  const Bytes map = {0, 129, 0, 0, 0, 0, 0, 9, 0xBA, 0x2D, 0xC3, 0x51, 0, 0, 14, 16}, ip = {0, 128, 0, 0, 0, 0, 0, 9, 203, 0, 113, 7};
  for (size_t n = 0; n <= 16; ++n) CHECK((wire::Read(Bytes(map.begin(), map.begin() + n).data(), n, 47661, nonce).kind == Kind::kMap) == (n == 16));
  for (size_t n = 0; n <= 12; ++n) CHECK((wire::Read(Bytes(ip.begin(), ip.begin() + n).data(), n, 47661, nonce).kind == Kind::kAddress) == (n == 12));
  CHECK(wire::Read(map.data(), 16, 47661, nonce).port == 50001 && wire::Read(ip.data(), 12, 47661, nonce).ip == kOutside);
  const Bytes big(2000, 0x81);
  CHECK(wire::Read(big.data(), big.size(), 47661, nonce).kind == Kind::kBad);

  for (const char* no : {"0.0.0.0", "10.1.2.3", "127.0.0.1", "100.64.0.1", "100.127.255.255", "169.254.1.1", "172.16.0.1", "172.31.9.9", "192.168.0.1",
                         "192.0.0.1", "224.0.0.1", "255.255.255.255"}) {
    uint32_t a = 0;
    CHECK(ParseIp4(no, &a) && !IsOutside(a) && Ip4(a) == no);
  }
  for (const char* yes : {"100.63.255.255", "100.128.0.1", "172.15.0.1", "172.32.0.1", "11.0.0.1", "192.0.1.1", "192.169.0.1", "8.8.8.8"}) {
    uint32_t a = 0;
    CHECK(ParseIp4(yes, &a) && IsOutside(a));
  }
}

// One question to a router: the answer, how long it took, and what stands on the router after Close().
struct Once {
  Mapping m;
  int64_t took;
};
static Once Ask(Router& r) {
  Once o;
  Keeper k(For(r));
  const int64_t t = Ms();
  o.m = k.Open();
  o.took = Ms() - t;
  if (o.m.way != Way::kNone) CHECK(!r.With([](Router& x) { return x.table.empty(); }));
  k.Close();
  const bool clean = Within(1500, [&] { return r.With([](Router& x) { return x.table.empty() && !x.port_zero; }); });
  CHECK(clean);
  if (!clean) std::printf("  left: %s\n", r.With([](Router& x) { return x.order + " asked " + std::to_string(x.asked); }).c_str());
  return o;
}

static void Answers() {
  {  // knows both: PCP, at once, and nothing by the other way
    Router r;
    const Once o = Ask(r);
    CHECK(o.m.way == Way::kPcp && o.m.ip == kOutside && o.m.port == 47661 && o.m.lease_s == 3600 && o.took < 200);
    CHECK(r.With([](Router& x) { return x.order == "Pp"; }));
  }
  {  // only NAT-PMP; another outside port and a shorter lease than asked
    Router r;
    r.With([](Router& x) { x.pcp = false, x.shift = 2340, x.lease = 600; });
    const Once o = Ask(r);
    CHECK(o.m.way == Way::kNatPmp && o.m.ip == kOutside && o.m.port == 50001 && o.m.lease_s == 600 && o.took < 200);
    CHECK(r.With([](Router& x) { return x.order == "Nn"; }));
  }
  {  // only PCP, other port
    Router r;
    r.With([](Router& x) { x.pmp = false, x.shift = 1; });
    const Once o = Ask(r);
    CHECK(o.m.way == Way::kPcp && o.m.port == 47662);
  }
  {  // PCP refused, NAT-PMP not
    Router r;
    r.With([](Router& x) { x.pcp_result = 2; });
    CHECK(Ask(r).m.way == Way::kNatPmp);
  }
  {  // both refused: told at once and why
    Router r;
    r.With([](Router& x) { x.pcp_result = 2, x.pmp_result = 2; });
    const Once o = Ask(r);
    CHECK(o.m.way == Way::kNone && o.m.heard && !o.m.behind && o.took < 200 && o.m.why.find("turned off") != std::string::npos);
  }
  {  // silent: short, and what it may have made by a lost answer is deleted
    Router r;
    r.With([](Router& x) { x.silent = true; });
    const Once o = Ask(r);
    CHECK(o.m.way == Way::kNone && !o.m.heard && o.took >= 1200 && o.took < 1700);
  }
  {  // nobody at that port
    uint16_t port;
    {
      Router gone;
      port = gone.port;
    }
    Router r;
    Options o = For(r);
    o.server_port = port;
    Keeper k(o);
    const int64_t t = Ms();
    CHECK(k.Open().way == Way::kNone && Ms() - t < 1700);
  }
  {  // no gateway, no port
    Router r;
    Options o = For(r);
    o.gateway = [](Gateway*, std::string* why) { return *why = "none", false; };
    CHECK(Keeper(o).Open().why == "none");
    o = For(r), o.port = 0;
    CHECK(Keeper(o).Open().way == Way::kNone && r.With([](Router& x) { return x.asked == 0; }));
  }
  {  // the first questions are lost
    Router r;
    r.With([](Router& x) { x.drop = 2; });
    const Once o = Ask(r);
    CHECK(o.m.way == Way::kPcp && o.took >= 200 && o.took < 900);
  }
  {  // slow
    Router r;
    r.With([](Router& x) { x.delay_ms = 400; });
    CHECK(Ask(r).m.way != Way::kNone);
  }
  // somebody else answers; a wrong nonce, port or length
  for (int i = 0; i < 4; ++i) {
    Router r;
    r.With([&](Router& x) {
      if (i == 0) x.stranger = true;
      if (i == 1) x.bad_nonce = true, x.pmp_result = 2;
      if (i == 2) x.other_port = true;
      if (i == 3) x.cut = 1;
    });
    const Once o = Ask(r);
    CHECK(o.m.way == Way::kNone && o.took < 3000);
    if (i == 0) CHECK(!o.m.heard);
  }
  {  // behind a second router: said so, and no port stays open
    for (const uint32_t ip : {0xC0A80005u, 0x64400001u}) {
      Router r;
      r.With([&](Router& x) { x.ip = ip; });
      const Once o = Ask(r);
      CHECK(o.m.way == Way::kNone && o.m.behind && o.took < 700);
    }
  }
}

// What the keeper told
struct Heard {
  std::mutex mu;
  std::vector<Event> all;
  std::function<void(const Event&)> Sink() {
    return [this](const Event& e) {
      std::lock_guard lock(mu);
      all.push_back(e);
    };
  }
  int Count(Event::Kind k) {
    std::lock_guard lock(mu);
    int n = 0;
    for (const Event& e : all) n += e.kind == k;
    return n;
  }
  Event Last() {
    std::lock_guard lock(mu);
    return all.back();
  }
};

static void Leases() {
  using Kind = Event::Kind;
  for (const bool pcp : {true, false}) {
    Router r;
    r.With([&](Router& x) { x.pcp = pcp, x.pmp = !pcp; });
    Options o = For(r);
    o.check_ms = 100, o.retry_ms = 50;
    Heard h;
    Keeper k(o);
    CHECK(k.Open().way == (pcp ? Way::kPcp : Way::kNatPmp));
    k.Keep(h.Sink());
    CHECK(Within(2000, [&] { return r.With([](Router& x) { return x.maps >= 4; }); }) && h.all.empty());  // asked again and again, nothing to tell
    r.Restart();
    CHECK(Within(2000, [&] { return h.Count(Kind::kRestarted) == 1; }));
    CHECK(r.With([](Router& x) { return x.table.size() == 1; }));  // open again
    Sleep(250);
    CHECK(h.Count(Kind::kRestarted) == 1 && h.Count(Kind::kMoved) == 0);
    r.With([](Router& x) { x.ip = kOutside + 1, x.shift = 7; });
    CHECK(Within(2000, [&] { return h.Count(Kind::kMoved) >= 1; }) && h.Last().now.ip == kOutside + 1 && h.Last().now.port == 47668);
    k.Close();
    CHECK(r.With([](Router& x) { return x.table.empty() && !x.port_zero; }));
    const int asked = r.With([](Router& x) { return x.asked; });
    Sleep(250);
    CHECK(r.With([](Router& x) { return x.asked; }) == asked);  // and then it is quiet
  }
  {  // a Cancel() that came just after the answer: the port is ours, so it is kept; after Close() it is not
    Router r;
    Options o = For(r);
    o.check_ms = 100;
    Keeper k(o);
    CHECK(k.Open().way == Way::kPcp);
    k.Cancel();
    k.Keep({});
    CHECK(Within(2000, [&] { return r.With([](Router& x) { return x.maps >= 4; }); }));
    k.Close();
    k.Keep({});
    const int maps = r.With([](Router& x) { return x.maps; });
    Sleep(300);
    CHECK(r.With([](Router& x) { return x.maps; }) == maps && r.With([](Router& x) { return x.table.empty(); }));
  }
  {  // the lease ends without an answer; the router comes back
    Router r;
    r.With([](Router& x) { x.lease = 2; });
    Options o = For(r);
    o.check_ms = 200, o.retry_ms = 50;  // (the usual patience for an answer: on a busy PC 100 ms were too short for the first)
    Heard h;
    Keeper k(o);
    CHECK(k.Open().way == Way::kPcp);
    k.Keep(h.Sink());
    r.With([](Router& x) { x.silent = true; });
    Sleep(1000);
    CHECK(h.Count(Kind::kLost) == 0);
    CHECK(Within(6000, [&] { return h.Count(Kind::kLost) == 1; }));
    r.With([](Router& x) { x.silent = false; });
    CHECK(Within(4000, [&] { return h.Count(Kind::kBack) == 1; }) && h.Count(Kind::kLost) == 1);
    // (a router that hangs doesn't hold the end up)
    r.With([](Router& x) { x.silent = true; });
    const int64_t t = Ms();
    k.Close();
    CHECK(Ms() - t < 600);
  }
}

static std::string Table(Router& r) {
  return r.With([](Router& x) {
    std::string s;
    for (const auto& [way, port] : x.table) s += way;
    return s;
  });
}

// upnp::Map: the two roads side by side. The UPnP stand-in looks `find_ms` for its router and then maps, or not.
static void Roads() {
  Router r;
  upnp::Parts parts;
  parts.router = For(r);
  struct {
    std::atomic<int> find_ms{0}, mapped{0}, removed{0}, runs{0};
    std::atomic<bool> there{true}, behind{false}, took{false};
    std::atomic<uint16_t> keep{0}, stale{0};
    std::string table;  // what PCP and NAT-PMP had on the router when UPnP mapped
  } u;
  parts.upnp = [&](uint16_t port, const std::string&, const upnp::Gate& gate) {
    upnp::Result x;
    Sleep(u.find_ms);
    if (!u.there) {
      x.note = "no UPnP router answered";
    } else if (gate.take()) {
      u.took = true;
      Sleep(30);  // (a message under way)
      u.table = Table(r);
      if (u.behind) x.behind = true, x.note = "behind";
      else ++u.mapped, x.mapped = true, x.external_ip = "203.0.113.9", x.external_port = port;
    } else {
      u.keep = gate.keep();
      x.stale_left = u.stale;
    }
    ++u.runs;
    return x;
  };
  parts.upnp_remove = [&](uint16_t port) { CHECK(port == 47661), ++u.removed; };
  upnp::SetPartsForTest(&parts);
  const auto again = [&] {
    u.mapped = u.removed = u.runs = 0, u.took = false, u.keep = 0, u.stale = 0, u.there = true, u.behind = false, u.table.clear();
    r.With([](Router& x) { x.silent = false, x.pcp_result = x.pmp_result = 0, x.delay_ms = 0, x.ip = kOutside, x.order.clear(), x.deletes = 0; });
  };

  // the router answers at once: the start doesn't wait for UPnP, which finds its router later and leaves the port alone
  again();
  u.find_ms = 500;
  int64_t t = Ms();
  upnp::Result m = upnp::Map(47661);
  CHECK(m.mapped && m.by == "PCP" && m.external_ip == "203.0.113.7" && m.external_port == 47661 && Ms() - t < 300 && u.runs == 0);
  CHECK(Within(2000, [&] { return u.runs == 1; }) && !u.took && u.keep == 47661 && Table(r) == "P");
  upnp::Unmap();
  CHECK(Table(r).empty() && u.mapped == 0 && u.removed == 0);

  // ... a crash's UPnP mapping at that very port goes with ours
  again();
  u.find_ms = 100, u.stale = 47661;
  m = upnp::Map(47661);
  CHECK(m.mapped && Within(2000, [&] { return u.runs == 1; }));
  Sleep(50);
  upnp::Unmap();
  CHECK(u.removed == 1 && Table(r).empty());

  // a router that is silent to the first road: UPnP doesn't wait for it, and nothing of it is left
  again();
  u.find_ms = 100;
  r.With([](Router& x) { x.silent = true; });
  t = Ms();
  m = upnp::Map(47661);
  CHECK(m.mapped && m.by == "UPnP" && m.external_ip == "203.0.113.9" && m.external_port == 47661 && Ms() - t < 600);
  CHECK(u.mapped == 1 && u.table.empty() && Table(r).empty());
  upnp::Unmap();
  CHECK(u.removed == 1);
  upnp::Unmap();
  CHECK(u.removed == 1);

  // a slow answer under way when UPnP is ready, at any moment: one mapping, never two
  for (int find = 0; find <= 300; find += 60) {
    again();
    u.find_ms = find;
    r.With([](Router& x) { x.delay_ms = 120; });
    m = upnp::Map(47661);
    CHECK(m.mapped && Within(2000, [&] { return u.runs == 1; }));
    Sleep(400);  // (every late answer is in)
    CHECK(int(Table(r).size()) + u.mapped == 1 && (m.by == "UPnP") == (u.mapped == 1));
    upnp::Unmap();
    Sleep(300);
    CHECK(Table(r).empty() && u.removed == u.mapped);
  }

  // refused here, mapped there; neither
  again();
  u.find_ms = 50;
  r.With([](Router& x) { x.pcp_result = x.pmp_result = 2; });
  m = upnp::Map(47661);
  CHECK(m.mapped && m.by == "UPnP");
  upnp::Unmap();
  again();
  u.there = false;
  r.With([](Router& x) { x.pcp_result = x.pmp_result = 2; });
  m = upnp::Map(47661);
  CHECK(!m.mapped && !m.behind && m.note.find("turned off") != std::string::npos && m.note.find("no UPnP router") != std::string::npos);
  upnp::Unmap();
  CHECK(u.removed == 0);

  // behind a second router, by either road
  again();
  u.find_ms = 300;
  r.With([](Router& x) { x.ip = 0x64400001; });
  m = upnp::Map(47661);
  CHECK(!m.mapped && m.behind && m.external_ip.empty() && m.note.find("100.64") == std::string::npos);
  CHECK(Within(2000, [&] { return u.runs == 1; }) && u.mapped == 0 && Table(r).empty());
  again();
  u.find_ms = 50, u.behind = true;
  r.With([](Router& x) { x.silent = true; });
  m = upnp::Map(47661);
  CHECK(!m.mapped && m.behind);
  upnp::Unmap();

  // a system without UPnP
  again();
  parts.upnp = nullptr;
  upnp::SetPartsForTest(&parts);
  m = upnp::Map(47661);
  CHECK(m.mapped && m.by == "PCP");
  upnp::Unmap();
  CHECK(Table(r).empty());
  upnp::SetPartsForTest(nullptr);
}

int main() {
#if defined(_WIN32)
  WSADATA wsa;
  if (WSAStartup(MAKEWORD(2, 2), &wsa) != 0) return 1;
#endif
  Messages();
  std::printf("messages\n");
  Answers();
  std::printf("answers\n");
  Leases();
  std::printf("leases\n");
  Roads();
  std::printf("test_portmap: %d checks, %d failed\n", g_checks.load(), g_failures.load());
  std::fflush(stdout);
  return g_failures ? 1 : 0;
}
