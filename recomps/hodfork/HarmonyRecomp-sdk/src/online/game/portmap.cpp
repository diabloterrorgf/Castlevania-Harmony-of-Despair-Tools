// OpenHoD online: PCP and NAT-PMP (portmap.h).

#include "portmap.h"

#include <algorithm>
#include <chrono>
#include <cstdio>
#include <cstring>
#include <random>
#include <utility>

#if defined(_WIN32)
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <winsock2.h>
#include <ws2tcpip.h>
#pragma comment(lib, "ws2_32.lib")
#else
#include <arpa/inet.h>
#include <cerrno>
#include <netinet/in.h>
#include <poll.h>
#include <sys/socket.h>
#include <unistd.h>
#if defined(__ANDROID__)
#include <android/multinetwork.h>
#endif
#endif

namespace online::game::portmap {
namespace {

constexpr int kSliceMs = 25;  // how soon a Cancel() is noticed

int64_t NowMs() {
  return std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::steady_clock::now().time_since_epoch()).count();
}

void Put16(std::vector<uint8_t>& b, uint16_t v) { b.push_back(static_cast<uint8_t>(v >> 8)), b.push_back(static_cast<uint8_t>(v)); }
void Put32(std::vector<uint8_t>& b, uint32_t v) { Put16(b, static_cast<uint16_t>(v >> 16)), Put16(b, static_cast<uint16_t>(v)); }
void PutIp(std::vector<uint8_t>& b, uint32_t ip) {  // (::ffff:a.b.c.d)
  b.insert(b.end(), 10, 0);
  Put16(b, 0xFFFF);
  Put32(b, ip);
}
uint16_t Get16(const uint8_t* p) { return static_cast<uint16_t>(p[0] << 8 | p[1]); }
uint32_t Get32(const uint8_t* p) { return static_cast<uint32_t>(Get16(p)) << 16 | Get16(p + 2); }

// A UDP socket that talks to one address only.
class Socket {
 public:
  Socket() {
#if defined(_WIN32)
    WSADATA wsa;
    up_ = WSAStartup(MAKEWORD(2, 2), &wsa) == 0;
#endif
  }
  ~Socket() {
#if defined(_WIN32)
    if (s_ != INVALID_SOCKET) closesocket(s_);
    if (up_) WSACleanup();
#else
    if (s_ >= 0) close(s_);
#endif
  }
  Socket(const Socket&) = delete;
  Socket& operator=(const Socket&) = delete;

  bool Open(const Gateway& to, uint16_t port) {
#if defined(_WIN32)
    if (!up_) return false;
    s_ = socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP);
    if (s_ == INVALID_SOCKET) return false;
#else
    s_ = socket(AF_INET, SOCK_DGRAM | SOCK_CLOEXEC, IPPROTO_UDP);
    if (s_ < 0) return false;
#endif
#if defined(__ANDROID__)
    if (to.network && android_setsocknetwork(static_cast<net_handle_t>(to.network), s_) != 0) return false;
#endif
    sockaddr_in a{};
    a.sin_family = AF_INET;
    a.sin_port = htons(port);
    a.sin_addr.s_addr = htonl(to.ip);
    if (connect(s_, reinterpret_cast<sockaddr*>(&a), sizeof(a)) != 0) return false;
    sockaddr_in me{};
#if defined(_WIN32)
    int len = sizeof(me);
#else
    socklen_t len = sizeof(me);
#endif
    if (getsockname(s_, reinterpret_cast<sockaddr*>(&me), &len) != 0) return false;
    self_ = ntohl(me.sin_addr.s_addr);
    return self_ != 0;
  }
  uint32_t Self() const { return self_; }

  void Send(const std::vector<uint8_t>& b) {
    if (!b.empty()) (void)send(s_, reinterpret_cast<const char*>(b.data()), static_cast<int>(b.size()), 0);
  }
  // >0: a message's size; 0: nothing within wait_ms; <0: nobody listens at that port.
  int Read(uint8_t* out, int size, int wait_ms) {
#if defined(_WIN32)
    WSAPOLLFD p{s_, POLLRDNORM, 0};
    if (WSAPoll(&p, 1, wait_ms) <= 0) return 0;
    const int n = recv(s_, reinterpret_cast<char*>(out), size, 0);
    if (n < 0) return WSAGetLastError() == WSAECONNRESET ? -1 : 0;  // (WSAEMSGSIZE: longer than any answer of theirs)
#else
    pollfd p{s_, POLLIN, 0};
    if (poll(&p, 1, wait_ms) <= 0) return 0;
    const auto n = static_cast<int>(recv(s_, out, static_cast<size_t>(size), 0));
    if (n < 0) return errno == ECONNREFUSED ? -1 : 0;
#endif
    return n;
  }

 private:
#if defined(_WIN32)
  SOCKET s_ = INVALID_SOCKET;
  bool up_ = false;
#else
  int s_ = -1;
#endif
  uint32_t self_ = 0;
};

std::string Refusal(const char* name, int result) {
  const bool pcp = std::strcmp(name, "PCP") == 0;
  const char* what = result == 2                               ? ": turned off there"
                     : !pcp && result == 3                     ? ": it is not online"
                     : (pcp ? result == 8 : result == 4)       ? ": it has no room for another port"
                     : pcp && result == 12                     ? ": something between this device and the router changes addresses"
                                                               : "";
  return std::string("the router refused by ") + name + " (" + std::to_string(result) + what + ")";
}

}  // namespace

bool IsOutside(uint32_t ip) {
  const uint32_t a = ip >> 24, b = ip >> 16 & 255, c = ip >> 8 & 255;
  return !(a == 0 || a == 10 || a == 127 || a >= 224 || (a == 100 && b >= 64 && b < 128) || (a == 169 && b == 254) ||
           (a == 172 && b >= 16 && b < 32) || (a == 192 && b == 168) || (a == 192 && b == 0 && c == 0));
}

std::string Ip4(uint32_t ip) {
  char buf[20];
  std::snprintf(buf, sizeof(buf), "%u.%u.%u.%u", ip >> 24, ip >> 16 & 255, ip >> 8 & 255, ip & 255);
  return buf;
}

bool ParseIp4(const std::string& text, uint32_t* out) {
  in_addr a{};
  if (inet_pton(AF_INET, text.c_str(), &a) != 1) return false;
  *out = ntohl(a.s_addr);
  return true;
}

const char* NameOf(Way way) { return way == Way::kPcp ? "PCP" : way == Way::kNatPmp ? "NAT-PMP" : "none"; }

namespace wire {

std::vector<uint8_t> AskAddress() { return {0, 0}; }

std::vector<uint8_t> AskMap(uint16_t inside, uint16_t outside, uint32_t lease_s) {
  if (inside == 0) return {};
  std::vector<uint8_t> b = {0, 1, 0, 0};  // version 0, map UDP
  Put16(b, inside);
  Put16(b, outside);
  Put32(b, lease_s);
  return b;
}

std::vector<uint8_t> AskPcp(const uint8_t nonce[12], uint32_t self, uint16_t inside, uint16_t outside, uint32_t outside_ip, uint32_t lease_s) {
  if (inside == 0) return {};
  std::vector<uint8_t> b = {2, 1, 0, 0};  // version 2, MAP
  Put32(b, lease_s);
  PutIp(b, self);
  b.insert(b.end(), nonce, nonce + 12);
  b.insert(b.end(), {17, 0, 0, 0});  // UDP
  Put16(b, inside);
  Put16(b, outside);
  PutIp(b, outside_ip);
  return b;
}

Answer Read(const uint8_t* d, size_t size, uint16_t inside, const uint8_t nonce[12]) {
  using Kind = Answer::Kind;
  Answer a;
  if (size < 8 || size > 1100 || !(d[1] & 0x80)) return a;
  if (d[0] == 0) {  // NAT-PMP
    a.result = Get16(d + 2);
    a.epoch = Get32(d + 4);
    if (a.result == 1) a.kind = Kind::kNoPcp;  // (it doesn't know version 2: the answer to our PCP question)
    else if (d[1] == 128 && a.result) a.kind = Kind::kAddress;
    else if (d[1] == 129 && a.result) a.kind = Kind::kMap;
    else if (d[1] == 128 && size >= 12) a.kind = Kind::kAddress, a.ip = Get32(d + 8);
    else if (d[1] == 129 && size >= 16 && Get16(d + 8) == inside) a.kind = Kind::kMap, a.port = Get16(d + 10), a.lease_s = Get32(d + 12);
    return a;
  }
  if (d[0] != 2 || size < 24 || size % 4) return a;
  a.result = d[3];
  a.epoch = Get32(d + 8);
  if (a.result == 1) {  // (it doesn't know version 0: the answer to our NAT-PMP question)
    a.kind = Kind::kNoNatPmp;
    return a;
  }
  if (size < 60) return a;
  if (d[1] != 0x81 || std::memcmp(d + 24, nonce, 12) != 0 || d[36] != 17 || Get16(d + 40) != inside) return a;
  static constexpr uint8_t kIp4[12] = {0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0xFF, 0xFF};
  if (!a.result && std::memcmp(d + 44, kIp4, 12) != 0) return a;  // (an outside address in IPv6: of no use to an IPv4 port)
  a.kind = Kind::kPcp;
  a.lease_s = Get32(d + 4);
  a.port = Get16(d + 42);
  a.ip = Get32(d + 56);
  return a;
}

}  // namespace wire

Keeper::Keeper(Options options) : o_(std::move(options)) {
  std::random_device random;
  for (uint8_t& b : nonce_) b = static_cast<uint8_t>(random());
}

Keeper::~Keeper() { Close(); }

void Keeper::Cancel() {
  {
    std::lock_guard lock(mu_);
    stop_.store(true);
  }
  cv_.notify_all();
}

// One round of questions: by both ways, or by the one that has our mapping.
Mapping Keeper::Ask(Way only) {
  using Kind = wire::Answer::Kind;
  Mapping m;
  Gateway to;
  if (o_.port == 0) {
    m.why = "no port";
    return m;
  }
  if (!o_.gateway(&to, &m.why)) return m;
  Socket s;
  if (!s.Open(to, o_.server_port)) {
    m.why = "the router can't be asked from here";
    return m;
  }

  bool pcp = only != Way::kNatPmp, pmp = only != Way::kPcp;  // still open: no yes and no refusal yet
  bool map_now = false, have_ip = false, have_map = false;
  uint32_t ip = 0, lease = 0;
  uint16_t port = 0;
  std::string refused;
  const uint16_t hint = now_.port ? now_.port : o_.port;
  const int64_t start = NowMs();
  int64_t end = start + o_.end_ms, ip_at = 0, map_at = 0;
  size_t sent = 0;

  const auto ask_pcp = [&] {
    sent_pcp_ = true;
    s.Send(wire::AskPcp(nonce_, s.Self(), o_.port, hint, now_.ip, o_.lease_s));
  };
  const auto ask_map = [&] {
    sent_pmp_ = true;
    map_at = NowMs();
    s.Send(wire::AskMap(o_.port, hint, o_.lease_s));
  };
  const auto clock = [&](uint32_t epoch) {
    const int64_t t = NowMs();
    // (RFC 6886 3.6: a clock that went on by less than 7/8 of ours, with two seconds' grace, was set back)
    if (epoch_at_ && static_cast<double>(epoch) + 2 < epoch_ + static_cast<double>(t - epoch_at_) / 1000 * 7 / 8) restarted_ = true;
    epoch_ = epoch, epoch_at_ = t;
  };

  while (!stop_.load()) {
    const int64_t t = NowMs() - start;
    if (pmp && have_ip && !map_now && (!pcp || NowMs() - ip_at >= o_.pcp_first_ms)) map_now = true, ask_map();
    if (pmp && map_now && !have_map && NowMs() - map_at >= 300) ask_map();
    if (sent < o_.send_ms.size() && t >= o_.send_ms[sent]) {
      ++sent;
      if (pcp) ask_pcp();
      if (pmp && !have_ip) s.Send(wire::AskAddress());
    }
    if ((!pcp && !pmp) || NowMs() >= end) break;

    uint8_t in[1101];
    const int n = s.Read(in, sizeof(in), kSliceMs);
    if (n == 0) continue;
    if (n < 0) {  // (nothing listens there; an answer that is under way won't come any more)
      if (m.heard) continue;
      m.why = "the router knows neither PCP nor NAT-PMP";
      return m;
    }
    const wire::Answer a = wire::Read(in, static_cast<size_t>(n), o_.port, nonce_);
    if (a.kind == Kind::kBad) continue;
    if (!m.heard) end = std::max(end, NowMs() + o_.end_ms);  // (it is there: a slow one may take its time)
    m.heard = true, heard_.store(true);
    if (a.kind == Kind::kNoPcp) {
      if (pcp && refused.empty()) refused = "the router doesn't know PCP";
      pcp = false;
      sent_pcp_ = false;
    } else if (a.kind == Kind::kNoNatPmp) {
      if (pmp && refused.empty()) refused = "the router doesn't know NAT-PMP";
      pmp = false;
    } else if (a.kind == Kind::kPcp) {
      if (map_now && pmp) continue;  // (too late: NAT-PMP is asked. Release() deletes both)
      if (!pcp) continue;
      if (a.result || !a.port || !a.ip || !a.lease_s) {
        refused = Refusal("PCP", a.result);
        pcp = false;
        continue;
      }
      clock(a.epoch);
      m.way = Way::kPcp, m.ip = a.ip, m.port = a.port, m.lease_s = a.lease_s;
      break;
    } else if (pmp) {
      if (a.result) {
        refused = Refusal("NAT-PMP", a.result);
        pmp = false;
        continue;
      }
      clock(a.epoch);
      if (a.kind == Kind::kAddress) {
        if (!a.ip) {
          refused = "the router is not online";
          pmp = false;
        } else if (!have_ip) {
          have_ip = true, ip = a.ip, ip_at = NowMs();
        }
      } else if (map_now) {
        if (!a.port || !a.lease_s) {
          refused = Refusal("NAT-PMP", 0);
          pmp = false;
        } else {
          have_map = true, port = a.port, lease = a.lease_s;
        }
      }
      if (pmp && have_ip && have_map) {
        m.way = Way::kNatPmp, m.ip = ip, m.port = port, m.lease_s = lease;
        break;
      }
    }
  }
  if (m.way == Way::kNone)
    m.why = stop_.load() ? "not needed any more" : !refused.empty() ? refused : m.heard ? "the router did not answer to the end" : "no answer by PCP or NAT-PMP";
  if (m.way != Way::kNone && !IsOutside(m.ip)) {
    m.way = Way::kNone, m.behind = true;
    m.why = "the router's own outside address is not a public one: it is behind a second router or the provider's";
  }
  return m;
}

// Deletes what may stand on the router: by both ways when both were asked.
void Keeper::Release() {
  using Kind = wire::Answer::Kind;
  if (!sent_pcp_ && !sent_pmp_) return;
  Gateway to;
  std::string why;
  Socket s;
  if (o_.gateway(&to, &why) && s.Open(to, o_.server_port)) {
    bool pcp = sent_pcp_, pmp = sent_pmp_;
    const int64_t start = NowMs();
    int sends = 0;
    while (pcp || pmp) {
      const int64_t t = NowMs() - start;
      if (sends < 2 && t >= sends * o_.close_ms / 2) {
        ++sends;
        if (pcp) s.Send(wire::AskPcp(nonce_, s.Self(), o_.port, 0, 0, 0));
        if (pmp) s.Send(wire::AskMap(o_.port, 0, 0));
        if (!heard_.load()) break;  // (a router that never said a word)
      }
      if (t >= o_.close_ms) break;
      uint8_t in[1101];
      const int n = s.Read(in, sizeof(in), kSliceMs);
      if (n < 0) break;
      if (n == 0) continue;
      const wire::Answer a = wire::Read(in, static_cast<size_t>(n), o_.port, nonce_);
      if (a.kind == Kind::kPcp || a.kind == Kind::kNoPcp) pcp = false;
      if (a.kind == Kind::kMap || a.kind == Kind::kNoNatPmp) pmp = false;
    }
  }
  sent_pcp_ = sent_pmp_ = false;
}

Mapping Keeper::Open() {
  Mapping m = Ask(Way::kNone);
  if (m.way == Way::kNone) Release();
  else now_ = m;
  return m;
}

void Keeper::Keep(std::function<void(const Event&)> on) {
  std::lock_guard lock(mu_);
  if (closed_ || thread_.joinable() || now_.way == Way::kNone) return;
  stop_.store(false);
  on_ = std::move(on);
  thread_ = std::thread([this] { Run(); });
}

void Keeper::Run() {
  int64_t until = NowMs() + int64_t{now_.lease_s} * 1000;  // when our mapping ends without a new answer
  int failures = 0;
  bool lost = false;
  const auto tell = [&](Event::Kind kind, const Mapping& m) {
    if (on_) on_({kind, m});
  };
  for (;;) {
    int64_t wait = std::max<int64_t>(std::min<int64_t>(o_.check_ms, int64_t{now_.lease_s} * 500), std::min(o_.check_ms, 1000));
    if (failures) wait = std::min<int64_t>(o_.check_ms, int64_t{o_.retry_ms} << std::min(failures - 1, 10));
    {
      std::unique_lock lock(mu_);
      if (cv_.wait_for(lock, std::chrono::milliseconds(wait), [&] { return stop_.load(); })) return;
    }
    restarted_ = false;
    // (the second try in a row by both ways: another router, or the same one with other settings)
    const Mapping m = Ask(failures ? Way::kNone : now_.way);
    if (stop_.load()) return;
    if (m.way == Way::kNone) {
      ++failures;
      if (!lost && (m.behind || NowMs() >= until)) {
        lost = true;
        tell(Event::Kind::kLost, m);
      }
      continue;
    }
    failures = 0;
    until = NowMs() + int64_t{m.lease_s} * 1000;
    const bool moved = m.ip != now_.ip || m.port != now_.port, was_lost = std::exchange(lost, false);
    now_ = m;
    if (restarted_) tell(Event::Kind::kRestarted, m);
    if (moved) tell(Event::Kind::kMoved, m);
    else if (was_lost) tell(Event::Kind::kBack, m);
  }
}

void Keeper::Close() {
  {
    std::lock_guard lock(mu_);
    closed_ = true;
  }
  Cancel();
  std::thread t;
  {
    std::lock_guard lock(mu_);
    t = std::move(thread_);
  }
  if (t.joinable()) t.join();
  Release();
}

}  // namespace online::game::portmap
