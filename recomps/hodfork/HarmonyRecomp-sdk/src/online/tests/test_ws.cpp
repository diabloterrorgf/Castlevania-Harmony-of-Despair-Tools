// OpenHoD online: the WebSocket to the room server (room/ws_winhttp.cpp; elsewhere ws_other.cpp and ws_frames.h) on this PC only, 127.0.0.1. Refusals and silence by a small
// server in here. With the real room server's address as argument (node tools/roomserver/dev.mjs --port N in the HoD Tools repo:
// test_ws http://127.0.0.1:N), a whole room over it, too.
#include <chrono>
#include <cstdio>
#include <memory>
#include <string>
#include <thread>
#include <vector>

#if defined(_WIN32)
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <winsock2.h>
#include <ws2tcpip.h>
using SockLen = int;
#else
#include <arpa/inet.h>
#include <netinet/in.h>
#include <sys/socket.h>
#include <unistd.h>
using SOCKET = int;
using SockLen = socklen_t;
constexpr SOCKET INVALID_SOCKET = -1;
constexpr int SD_SEND = SHUT_WR;
static void closesocket(SOCKET s) { shutdown(s, SHUT_RDWR), close(s); }
#endif

#include "../room/code.h"
#include "../room/door.h"
#include "../room/ws_frames.h"
#include "fake_seal.h"

using namespace online::room;
using Type = DoorEvent::Type;

static int g_failures = 0;
#define CHECK(cond)                                               \
  do {                                                            \
    if (!(cond)) {                                                \
      std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); \
      ++g_failures;                                               \
    }                                                             \
  } while (0)

static uint64_t NowMs() {
  return static_cast<uint64_t>(std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::steady_clock::now().time_since_epoch()).count());
}

// Answers each connection with one text and closes it; an empty text: says nothing.
struct Answerer {
  SOCKET listener = INVALID_SOCKET;
  std::string answer, asked;
  std::vector<SOCKET> kept;
  std::thread thread;
  int port = 0;
  explicit Answerer(std::string a) : answer(std::move(a)) {
    listener = socket(AF_INET, SOCK_STREAM, 0);
    sockaddr_in at{};
    at.sin_family = AF_INET, at.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
    bind(listener, reinterpret_cast<sockaddr*>(&at), sizeof at);
    listen(listener, 5);
    SockLen size = sizeof at;
    getsockname(listener, reinterpret_cast<sockaddr*>(&at), &size);
    port = ntohs(at.sin_port);
    thread = std::thread([this] {
      for (;;) {
        const SOCKET c = accept(listener, nullptr, nullptr);
        if (c == INVALID_SOCKET) return;
        char buffer[4096];
        const int n = recv(c, buffer, sizeof buffer, 0);
        asked.assign(buffer, n > 0 ? n : 0);
        if (answer.empty()) { kept.push_back(c); continue; }
        send(c, answer.data(), static_cast<int>(answer.size()), 0);
        shutdown(c, SD_SEND);
        closesocket(c);
      }
    });
  }
  ~Answerer() {
    closesocket(listener);
    thread.join();
    for (SOCKET c : kept) closesocket(c);
  }
  std::string Url() const { return "http://127.0.0.1:" + std::to_string(port); }
};

static std::vector<SocketEvent> Ask(const std::string& server, int wait_ms) {
  auto s = OpenSocket({server, "/v1/join/K7QM4X", {{"X-HoD-Protocol", "31"}}});
  std::vector<SocketEvent> e;
  for (const uint64_t end = NowMs() + wait_ms; e.empty() && NowMs() < end; std::this_thread::sleep_for(std::chrono::milliseconds(5))) s->Poll(&e);
  return e;
}

static bool Until(std::initializer_list<Door*> doors, std::vector<std::vector<DoorEvent>>* events, int wait_ms, const std::function<bool()>& done) {
  events->resize(doors.size());
  for (const uint64_t end = NowMs() + wait_ms; NowMs() < end; std::this_thread::sleep_for(std::chrono::milliseconds(2))) {
    size_t i = 0;
    for (Door* d : doors) d->Poll(NowMs(), &(*events)[i++]);
    if (done()) return true;
  }
  return false;
}
static const DoorEvent* Has(const std::vector<DoorEvent>& e, Type t) {
  for (auto& x : e) if (x.type == t) return &x;
  return nullptr;
}
static Bytes Message(const std::string& from, const std::string& to) {
  Bytes m;
  for (auto [n, s] : {std::pair{8, "str:" + from}, {10, "str:" + to}}) {
    m.push_back(static_cast<uint8_t>(n << 3 | 2)), m.push_back(static_cast<uint8_t>(s.size()));
    m.insert(m.end(), s.begin(), s.end());
  }
  return m;
}

static void RealServer(const std::string& url) {
  const auto connect = [](const SocketRequest& r) { return OpenSocket(r); };
  Door host(connect, url, 31), a(connect, url, 31), b(connect, url, 31), stranger(connect, url, 31), old(connect, url, 30);
  std::vector<std::vector<DoorEvent>> e;
  host.Host();
  CHECK(Until({&host}, &e, 5000, [&] { return !host.Code().empty() && Has(e[0], Type::kReady); }));
  std::printf("  a room: %zu signs\n", host.Code().size());
  a.Join(host.Code());
  CHECK(Until({&host, &a}, &e, 5000, [&] { return Has(e[1], Type::kReady) && Has(e[0], Type::kPass); }));
  CHECK(Has(e[1], Type::kPass) && Has(e[1], Type::kPass)->pass.ttl_s > 0 && a.JoinKey() == host.JoinKey() && a.Self() == 2);
  b.Join(host.Code());
  CHECK(Until({&host, &a, &b}, &e, 5000, [&] { return Has(e[2], Type::kReady) != nullptr; }));
  CHECK(a.SendSignal(3, Message("m2", "m3")) && b.SendSignal(1, Message("m3", "m1")));
  CHECK(Until({&host, &a, &b}, &e, 5000, [&] { return Has(e[0], Type::kSignal) && Has(e[2], Type::kSignal); }));
  std::string wrong = host.Code();
  wrong[11] = wrong[11] == 'A' ? 'B' : 'A';
  stranger.Join(wrong);
  old.Join(host.Code());
  std::vector<std::vector<DoorEvent>> f;
  CHECK(Until({&host, &a, &b, &stranger, &old}, &f, 5000, [&] { return Has(f[3], Type::kFailed) && Has(f[4], Type::kFailed); }));
  CHECK(Has(f[3], Type::kFailed) && Has(f[3], Type::kFailed)->word == word::kWrongKey);
  CHECK(Has(f[4], Type::kFailed) && Has(f[4], Type::kFailed)->word == word::kOtherVersion && Has(f[4], Type::kFailed)->host_protocol == 31);
  a.Bye();
  CHECK(Until({&host, &b}, &f, 5000, [&] { return Has(f[0], Type::kGone) && Has(f[1], Type::kGone); }));   // ("bye" got out before the line was closed)
  host.Remove(3, word::kRefused);
  std::vector<std::vector<DoorEvent>> g;
  CHECK(Until({&host, &b}, &g, 5000, [&] { return Has(g[1], Type::kFailed) != nullptr; }) && Has(g[1], Type::kFailed)->word == word::kRefused);
  host.Bye();
  Door late(connect, url, 31);
  std::this_thread::sleep_for(std::chrono::milliseconds(300));
  late.Join(host.Code());
  CHECK(Until({&late}, &g, 5000, [&] { return Has(g[0], Type::kFailed) != nullptr; }) && Has(g[0], Type::kFailed)->word == word::kNoRoom);
}

// The protocol by hand (what Linux and Android use), without a connection.
static void Frames() {
  using R = std::vector<std::string>;
  const auto server = [](uint8_t first, const std::string& data) {
    std::string f(1, static_cast<char>(first));
    if (data.size() < 126) f += static_cast<char>(data.size());
    else f += static_cast<char>(126), f += static_cast<char>(data.size() >> 8), f += static_cast<char>(data.size() & 255);
    return f + data;
  };
  const std::string big(5000, 'x');
  const std::string all = server(0x81, "one") + server(0x01, "tw") + server(0x89, "p") + server(0x80, "o") + server(0x81, big) + server(0x81, "");
  for (size_t piece : {size_t{1}, size_t{7}, all.size()}) {
    ws::Reader r;
    R texts;
    std::string reply;
    bool ok = true;
    for (size_t i = 0; i < all.size(); i += piece) ok = ok && r.Take(std::string_view(all).substr(i, piece), &texts, &reply);
    CHECK(ok && texts == (R{"one", "two", big, ""}));
    CHECK(reply.size() == 7 && static_cast<uint8_t>(reply[0]) == 0x8A && static_cast<uint8_t>(reply[1]) == 0x81 && (reply[6] ^ reply[2]) == 'p');
  }
  const std::string close("\x03\xE8" "bye", 5);
  // (among them: heads alone that announce too much, refused before any of it comes)
  for (const std::string& bad : {server(0x88, close), server(0x82, "binary"), server(0x80, "a rest of nothing"), server(0xC1, "packed"), server(0x01, "a") + server(0x81, "b"),
                                 std::string("\x81\x85" "12345678", 10), std::string("\x81\x7E\x40\x00", 4), std::string("\x81\x7F\x00\x00\x00\x01\x00\x00\x00\x00", 10), server(0x09, "half a ping")}) {
    ws::Reader r;
    R texts;
    std::string reply;
    CHECK(!r.Take(bad, &texts, &reply));
  }
  for (size_t n : {size_t{0}, size_t{5}, size_t{125}, size_t{126}, size_t{65535}, size_t{70000}}) {
    const std::string f = ws::Frame(ws::kText, std::string(n, 'z'));
    CHECK(f.size() == n + 4 + (n < 126 ? 2 : n < 65536 ? 4 : 10) && (static_cast<uint8_t>(f[1]) & 0x80));
  }
  CHECK(ws::Split("https://a.b").port == 443 && ws::Split("https://a.b:8443").port == 8443 && ws::Split("http://127.0.0.1:80").host == "127.0.0.1");
  CHECK(ws::Answer("HTTP/1.1 101 Switching Protocols\r\nUpgrade: WebSocket\r\n").type == SocketEvent::Type::kOpen);
  CHECK(ws::Answer("HTTP/1.1 101 Switching Protocols\r\n").word == "down" && ws::Answer("SSH-2.0\r\n").word == "unreachable" && ws::Answer("").word == "unreachable");
  const SocketEvent e = ws::Answer("HTTP/1.1 503 No\r\nx-hod-error:limit\r\nX-HoD-Until:  1800000000 \r\n");
  CHECK(e.word == "limit" && e.until == 1800000000);
}

int main(int argc, char** argv) {
#if defined(_WIN32)
  WSADATA wsa;
  WSAStartup(MAKEWORD(2, 2), &wsa);
#endif
  Frames();
  {
    Answerer full("HTTP/1.1 429 Too Many Requests\r\nX-HoD-Error: slow_down\r\nRetry-After: 42\r\nX-HoD-Until: 1800000000\r\nContent-Length: 0\r\n\r\n");
    auto e = Ask(full.Url(), 5000);
    CHECK(e.size() == 1 && e[0].type == SocketEvent::Type::kClosed && e[0].word == "slow_down" && e[0].retry_s == 42 && e[0].until == 1800000000);
    CHECK(full.asked.starts_with("GET /v1/join/K7QM4X HTTP/1.1") && full.asked.find("X-HoD-Protocol: 31") != std::string::npos &&
          full.asked.find("Cookie") == std::string::npos);
  }
  {
    Answerer other("HTTP/1.1 409 Conflict\r\nX-HoD-Error: other_version\r\nX-HoD-Host-Protocol: 30\r\nContent-Length: 0\r\n\r\n");
    auto e = Ask(other.Url(), 5000);
    CHECK(e.size() == 1 && e[0].word == "other_version" && e[0].host_protocol == 30);
  }
  {
    const std::string to = "https://" + std::string(200, 'a');
    Answerer moved("HTTP/1.1 421 Misdirected Request\r\nX-HoD-Error: moved\r\nX-HoD-Move: " + to + "\r\nContent-Length: 0\r\n\r\n");
    auto e = Ask(moved.Url(), 5000);
    CHECK(e.size() == 1 && e[0].word == "moved" && e[0].move == to);
    CHECK(ws::Answer("HTTP/1.1 421 No\r\nX-HoD-Error: moved\r\nX-HoD-Move: " + to + "\r\n").move == to);
  }
  {
    Answerer cloudflare("HTTP/1.1 429 Too Many Requests\r\nContent-Type: text/html\r\nContent-Length: 5\r\n\r\nerror");
    auto e = Ask(cloudflare.Url(), 5000);
    CHECK(e.size() == 1 && e[0].word == "down");
  }
  {
    Answerer away("HTTP/1.1 302 Found\r\nLocation: http://127.0.0.1:1/\r\nContent-Length: 0\r\n\r\n");
    auto e = Ask(away.Url(), 5000);
    CHECK(e.size() == 1 && e[0].word == "down");   // (never followed)
  }
  {
    int port;
    { Answerer gone("x"); port = gone.port; }
    auto e = Ask("http://127.0.0.1:" + std::to_string(port), 9000);
    CHECK(e.size() == 1 && e[0].word == "unreachable");
    e = Ask("http://example.org", 2000);   // (not asked at all)
    CHECK(e.size() == 1 && e[0].word == "unreachable");
  }
  {
    // A server that says nothing: whoever gives up doesn't wait for it.
    Answerer silent("");
    const uint64_t t = NowMs();
    CHECK(Ask(silent.Url(), 300).empty() && NowMs() - t < 1500);
    std::this_thread::sleep_for(std::chrono::milliseconds(200));
  }
  if (argc > 1) RealServer(argv[1]);
  std::printf("test_ws: %d failed%s\n", g_failures, argc > 1 ? "" : " (without the real room server)");
  return g_failures ? 1 : 0;
}
