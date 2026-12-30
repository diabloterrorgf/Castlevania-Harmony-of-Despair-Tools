// OpenHoD online: one WebSocket to the room server (docs/research/OPENHOD_ROOM_CODE_INTERFACE.md §4 in the HoD Tools repo), as
// client.h sees it. Nothing here blocks: connecting, sending and receiving run on threads of the socket's own.
#pragma once

#include <cstdint>
#include <functional>
#include <memory>
#include <string>
#include <utility>
#include <vector>

namespace online::room {

struct SocketRequest {
  std::string server;  // "https://name[:port]" or "http://127.0.0.1:port" (GoodServerAddress, server.h)
  std::string path;    // "/v1/open"
  std::vector<std::pair<std::string, std::string>> headers;
};

struct SocketEvent {
  enum class Type : uint8_t {
    kOpen,
    kText,    // `text`
    kClosed,  // it is over; or it never opened: `word` says why then ("" = it was open before)
  };
  Type type = Type::kClosed;
  std::string text;
  std::string word;          // X-HoD-Error, or "down" (another answer), or "unreachable" (no answer)
  int retry_s = 0;           // Retry-After
  int64_t until = 0;         // X-HoD-Until
  int host_protocol = 0;     // X-HoD-Host-Protocol
  std::string move;          // X-HoD-Move, with the word "moved"
};

class Socket {
 public:
  virtual ~Socket() = default;  // closes it once what was sent is out (in the background, a few seconds at most); returns at once
  virtual void Send(const std::string& text) = 0;
  virtual void Poll(std::vector<SocketEvent>* events) = 0;
};

using Connector = std::function<std::unique_ptr<Socket>(const SocketRequest&)>;

// What the server sends is bounded before it is kept: a longer message (the longest it needs is 12,000 signs of a member's bytes and
// a little around them), or more of them than anybody could be behind with, ends the connection.
constexpr size_t kMaxServerText = 16 * 1024 - 1;
constexpr size_t kMaxServerWaiting = 1024;

// This system's own (ws_winhttp.cpp; ws_other.cpp).
std::unique_ptr<Socket> OpenSocket(const SocketRequest& request);

}  // namespace online::room
