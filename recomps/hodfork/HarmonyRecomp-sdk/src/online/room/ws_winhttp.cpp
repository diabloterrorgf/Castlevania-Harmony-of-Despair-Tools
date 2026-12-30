// OpenHoD online: the WebSocket to the room server on Windows, by the system's WinHTTP (socket.h). TLS and the check of the
// server's certificate are WinHTTP's defaults and are never loosened.
//
// Two threads for each socket: one connects and then receives, one sends. They share State with the Socket object and outlive
// it: its end only tells them to stop, and closing WinHTTP's handles wakes whoever waits in it.
#if defined(_WIN32)

#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <winhttp.h>

#include <condition_variable>
#include <cstdlib>
#include <deque>
#include <mutex>
#include <thread>

#include "code.h"
#include "server.h"
#include "socket.h"

#pragma comment(lib, "winhttp")

namespace online::room {
namespace {

constexpr int kConnectMs = 10000;
constexpr size_t kMaxQueue = 256;

struct State {
  std::mutex mu;
  std::condition_variable cv;
  std::vector<SocketEvent> events;
  std::deque<std::string> out;
  bool stop = false;   // the Socket object is gone: what is queued still goes out
  bool ended = false;  // no more sending
  HINTERNET session = nullptr, connection = nullptr, request = nullptr, socket = nullptr;

  void Push(SocketEvent e) {
    std::lock_guard lock(mu);
    events.push_back(std::move(e));
  }
  size_t Waiting() {
    std::lock_guard lock(mu);
    return events.size();
  }
  // Whoever waits in WinHTTP comes back with an error.
  void CloseHandles() {
    HINTERNET all[4];
    {
      std::lock_guard lock(mu);
      ended = true;
      all[0] = std::exchange(socket, nullptr);
      all[1] = std::exchange(request, nullptr);
      all[2] = std::exchange(connection, nullptr);
      all[3] = std::exchange(session, nullptr);
    }
    cv.notify_all();
    for (HINTERNET h : all) if (h) WinHttpCloseHandle(h);
  }
  // A handle made while the object ended isn't kept.
  bool Keep(HINTERNET State::* where, HINTERNET h) {
    if (!h) return false;
    {
      std::lock_guard lock(mu);
      if (!stop && !ended) {
        this->*where = h;
        return true;
      }
    }
    WinHttpCloseHandle(h);
    return false;
  }
};

std::wstring Wide(const std::string& s) { return {s.begin(), s.end()}; }  // (addresses, header words: ASCII)

std::string Header(HINTERNET request, const wchar_t* name) {
  wchar_t text[256];  // (the longest: X-HoD-Move)
  DWORD size = sizeof text;
  if (!WinHttpQueryHeaders(request, WINHTTP_QUERY_CUSTOM, name, text, &size, WINHTTP_NO_HEADER_INDEX)) return {};
  std::string out;
  for (DWORD i = 0; i < size / sizeof(wchar_t); ++i) out += text[i] < 0x80 ? static_cast<char>(text[i]) : '?';
  return out;
}

void SendLoop(std::shared_ptr<State> s, HINTERNET socket) {
  for (;;) {
    std::string text;
    {
      std::unique_lock lock(s->mu);
      s->cv.wait(lock, [&] { return s->ended || s->stop || !s->out.empty(); });
      if (s->ended) return;
      if (s->out.empty()) break;  // (stop, and all is out)
      text = std::move(s->out.front());
      s->out.pop_front();
    }
    if (WinHttpWebSocketSend(socket, WINHTTP_WEB_SOCKET_UTF8_MESSAGE_BUFFER_TYPE, text.data(), static_cast<DWORD>(text.size())) != NO_ERROR) break;
  }
  WinHttpWebSocketShutdown(socket, WINHTTP_WEB_SOCKET_SUCCESS_CLOSE_STATUS, nullptr, 0);
  Sleep(500);  // (the last message has left the PC by then, whether the server answers or not)
  s->CloseHandles();
}

void Connect(std::shared_ptr<State> s, SocketRequest r) {
  const auto fail = [&](const char* why) {
    s->CloseHandles();
    SocketEvent e;
    e.word = why;
    s->Push(std::move(e));
  };
  const bool tls = r.server.starts_with("https://");
  std::string host = r.server.substr(tls ? 8 : 7);
  INTERNET_PORT port = tls ? INTERNET_DEFAULT_HTTPS_PORT : INTERNET_DEFAULT_HTTP_PORT;
  if (const size_t colon = host.find(':'); colon != std::string::npos) {
    port = static_cast<INTERNET_PORT>(std::atoi(host.c_str() + colon + 1));
    host.resize(colon);
  }
  if (!GoodServerAddress(r.server)) return fail(word::kUnreachable);
  // (the handles are used by their own names here: State's go empty when the Socket ends meanwhile)
  const HINTERNET session = WinHttpOpen(L"OpenHoD", tls ? WINHTTP_ACCESS_TYPE_AUTOMATIC_PROXY : WINHTTP_ACCESS_TYPE_NO_PROXY, WINHTTP_NO_PROXY_NAME,
                                            WINHTTP_NO_PROXY_BYPASS, 0);
  if (!s->Keep(&State::session, session)) return fail(word::kUnreachable);
  WinHttpSetTimeouts(session, kConnectMs, kConnectMs, kConnectMs, kConnectMs);
  const HINTERNET connection = WinHttpConnect(session, Wide(host).c_str(), port, 0);
  if (!s->Keep(&State::connection, connection)) return fail(word::kUnreachable);
  const HINTERNET request = WinHttpOpenRequest(connection, L"GET", Wide(r.path).c_str(), nullptr, WINHTTP_NO_REFERER,
                                                   WINHTTP_DEFAULT_ACCEPT_TYPES, tls ? WINHTTP_FLAG_SECURE : 0);
  if (!s->Keep(&State::request, request)) return fail(word::kUnreachable);
  // (a redirect would carry our words somewhere else, and cookies have no use)
  DWORD off = WINHTTP_DISABLE_REDIRECTS | WINHTTP_DISABLE_COOKIES | WINHTTP_DISABLE_AUTHENTICATION;
  WinHttpSetOption(request, WINHTTP_OPTION_DISABLE_FEATURE, &off, sizeof off);
  WinHttpSetOption(request, WINHTTP_OPTION_UPGRADE_TO_WEB_SOCKET, nullptr, 0);
  for (const auto& [name, value] : r.headers)
    WinHttpAddRequestHeaders(request, Wide(name + ": " + value).c_str(), static_cast<DWORD>(-1), WINHTTP_ADDREQ_FLAG_ADD);
  if (!WinHttpSendRequest(request, WINHTTP_NO_ADDITIONAL_HEADERS, 0, WINHTTP_NO_REQUEST_DATA, 0, 0, 0) || !WinHttpReceiveResponse(request, nullptr))
    return fail(word::kUnreachable);
  DWORD status = 0, size = sizeof status;
  WinHttpQueryHeaders(request, WINHTTP_QUERY_STATUS_CODE | WINHTTP_QUERY_FLAG_NUMBER, WINHTTP_HEADER_NAME_BY_INDEX, &status, &size, WINHTTP_NO_HEADER_INDEX);
  if (status != HTTP_STATUS_SWITCH_PROTOCOLS) {
    SocketEvent e;
    e.word = Header(request, L"X-HoD-Error");
    if (e.word.empty()) e.word = word::kDown;  // (Cloudflare itself, when the day's free requests are used up)
    e.retry_s = std::atoi(Header(request, L"Retry-After").c_str());
    e.until = std::atoll(Header(request, L"X-HoD-Until").c_str());
    e.move = Header(request, L"X-HoD-Move");
    e.host_protocol = std::atoi(Header(request, L"X-HoD-Host-Protocol").c_str());
    s->CloseHandles();
    return s->Push(std::move(e));
  }
  HINTERNET socket = WinHttpWebSocketCompleteUpgrade(request, 0);
  if (!s->Keep(&State::socket, socket)) return fail(word::kUnreachable);
  {
    // (waiting for the server's next word has no limit: client.h asks for a sign of life itself)
    DWORD forever = 0;
    WinHttpSetOption(socket, WINHTTP_OPTION_RECEIVE_TIMEOUT, &forever, sizeof forever);
    SocketEvent e;
    e.type = SocketEvent::Type::kOpen;
    s->Push(std::move(e));
  }
  std::thread(SendLoop, s, socket).detach();

  std::string text;
  std::vector<char> buffer(4 * 1024);
  for (;;) {
    DWORD got = 0;
    WINHTTP_WEB_SOCKET_BUFFER_TYPE type{};
    if (WinHttpWebSocketReceive(socket, buffer.data(), static_cast<DWORD>(buffer.size()), &got, &type) != NO_ERROR ||
        type == WINHTTP_WEB_SOCKET_CLOSE_BUFFER_TYPE)
      break;
    if (text.size() + got > kMaxServerText || s->Waiting() >= kMaxServerWaiting) break;
    text.append(buffer.data(), got);
    if (type == WINHTTP_WEB_SOCKET_UTF8_FRAGMENT_BUFFER_TYPE || type == WINHTTP_WEB_SOCKET_BINARY_FRAGMENT_BUFFER_TYPE) continue;
    SocketEvent e;
    e.type = SocketEvent::Type::kText;
    e.text = std::exchange(text, {});
    s->Push(std::move(e));
  }
  s->CloseHandles();
  s->Push({});  // (kClosed, no word: it was open)
}

class WinSocket final : public Socket {
 public:
  explicit WinSocket(const SocketRequest& r) { std::thread(Connect, state_, r).detach(); }
  ~WinSocket() override {
    bool open;
    {
      std::lock_guard lock(state_->mu);
      state_->stop = true;
      open = state_->socket != nullptr;
    }
    if (open) state_->cv.notify_all();  // (the sender ends it, once all is out)
    else state_->CloseHandles();
  }
  void Send(const std::string& text) override {
    {
      std::lock_guard lock(state_->mu);
      if (state_->ended || state_->out.size() >= kMaxQueue) return;
      state_->out.push_back(text);
    }
    state_->cv.notify_all();
  }
  void Poll(std::vector<SocketEvent>* events) override {
    std::lock_guard lock(state_->mu);
    for (auto& e : state_->events) events->push_back(std::move(e));
    state_->events.clear();
  }

 private:
  std::shared_ptr<State> state_ = std::make_shared<State>();
};

}  // namespace

std::unique_ptr<Socket> OpenSocket(const SocketRequest& request) { return std::make_unique<WinSocket>(request); }

}  // namespace online::room

#endif
