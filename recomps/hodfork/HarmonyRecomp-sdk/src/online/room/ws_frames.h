// OpenHoD online: the WebSocket protocol by hand (RFC 6455), for systems without one of their own (ws_other.cpp): only what the
// room server and we use: text messages, ping, close. No socket and no clock in here. Header only.
#pragma once

#include <algorithm>
#include <cstdint>
#include <cstdlib>
#include <random>
#include <string>
#include <string_view>
#include <vector>

#include "base64.h"
#include "code.h"
#include "socket.h"

namespace online::room::ws {

struct Address {
  bool tls = true;
  std::string host;
  int port = 443;
};
// (of an address that GoodServerAddress took)
inline Address Split(const std::string& server) {
  Address a;
  a.tls = server.starts_with("https://");
  a.host = server.substr(a.tls ? 8 : 7);
  a.port = a.tls ? 443 : 80;
  if (const size_t colon = a.host.find(':'); colon != std::string::npos) {
    a.port = std::atoi(a.host.c_str() + colon + 1);
    a.host.resize(colon);
  }
  return a;
}

inline std::string Request(const SocketRequest& r) {
  const Address a = Split(r.server);
  Bytes key(16);
  std::random_device rd;
  for (auto& b : key) b = static_cast<uint8_t>(rd());
  std::string t = "GET " + r.path + " HTTP/1.1\r\nHost: " + a.host + (a.port == (a.tls ? 443 : 80) ? std::string() : ":" + std::to_string(a.port)) +
                  "\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Version: 13\r\nSec-WebSocket-Key: " + ToBase64(key) +
                  "\r\nUser-Agent: OpenHoD\r\n";
  for (const auto& [name, value] : r.headers) t += name + ": " + value + "\r\n";
  return t + "\r\n";
}

// The answer to it. `head`: everything up to and with the empty line. An open connection, or a kClosed event with its word.
inline SocketEvent Answer(std::string_view head) {
  SocketEvent e;
  const auto lower = [](std::string_view s) {
    std::string out(s);
    for (char& c : out) if (c >= 'A' && c <= 'Z') c = static_cast<char>(c - 'A' + 'a');
    return out;
  };
  const auto trim = [](std::string_view s) {
    while (!s.empty() && (s.front() == ' ' || s.front() == '\t')) s.remove_prefix(1);
    while (!s.empty() && (s.back() == ' ' || s.back() == '\t')) s.remove_suffix(1);
    return s;
  };
  size_t at = head.find("\r\n");
  const std::string_view first = head.substr(0, at);
  const bool switched = first.starts_with("HTTP/1.1 101");
  bool websocket = false;
  while (at != std::string_view::npos && at + 2 < head.size()) {
    const size_t end = head.find("\r\n", at + 2);
    const std::string_view line = head.substr(at + 2, end == std::string_view::npos ? end : end - at - 2);
    at = end;
    const size_t colon = line.find(':');
    if (colon == std::string_view::npos) continue;
    const std::string name = lower(line.substr(0, colon)), value(trim(line.substr(colon + 1)));
    if (name == "upgrade") websocket = lower(value) == "websocket";
    else if (name == "x-hod-error") e.word = value;
    else if (name == "retry-after") e.retry_s = std::atoi(value.c_str());
    else if (name == "x-hod-until") e.until = std::atoll(value.c_str());
    else if (name == "x-hod-move") e.move = value;
    else if (name == "x-hod-host-protocol") e.host_protocol = std::atoi(value.c_str());
  }
  if (switched && websocket) {
    e = {};
    e.type = SocketEvent::Type::kOpen;
  } else if (e.word.empty()) {
    e.word = first.starts_with("HTTP/") ? word::kDown : word::kUnreachable;
  }
  return e;
}

enum Op : uint8_t { kMore = 0, kText = 1, kClose = 8, kPing = 9, kPong = 10 };

// One frame of ours: whole, and masked, as a client has to.
inline std::string Frame(Op op, std::string_view data) {
  std::string f;
  f += static_cast<char>(0x80 | op);
  const size_t n = data.size();
  if (n < 126) {
    f += static_cast<char>(0x80 | n);
  } else if (n < 65536) {
    f += static_cast<char>(0x80 | 126), f += static_cast<char>(n >> 8), f += static_cast<char>(n & 255);
  } else {
    f += static_cast<char>(0x80 | 127);
    for (int i = 7; i >= 0; --i) f += static_cast<char>(static_cast<uint64_t>(n) >> 8 * i & 255);
  }
  std::random_device rd;
  char mask[4];
  for (char& c : mask) c = static_cast<char>(rd());
  f.append(mask, 4);
  for (size_t i = 0; i < n; ++i) f += static_cast<char>(data[i] ^ mask[i & 3]);
  return f;
}

// Puts the server's frames together.
class Reader {
 public:
  // Takes what came. `texts`: whole messages. `reply`: what has to go back (a pong, a close). False: the connection is over
  // (closed, or not by the protocol).
  bool Take(std::string_view more, std::vector<std::string>* texts, std::string* reply) {
    in_.append(more);
    for (;;) {
      if (in_.size() < 2) return true;
      const auto byte = [&](size_t i) { return static_cast<uint8_t>(in_[i]); };
      const uint8_t op = byte(0) & 15;
      const bool last = byte(0) & 0x80;
      if ((byte(0) & 0x70) || (byte(1) & 0x80)) return false;  // (extensions we didn't ask for; a server doesn't mask)
      uint64_t n = byte(1) & 127;
      size_t head = 2;
      if (n == 126) {
        if (in_.size() < 4) return true;
        n = static_cast<uint64_t>(byte(2)) << 8 | byte(3), head = 4;
      } else if (n == 127) {
        if (in_.size() < 10) return true;
        n = 0;
        for (size_t i = 2; i < 10; ++i) n = n << 8 | byte(i);
        head = 10;
      }
      if (n > kMaxServerText || text_.size() + n > kMaxServerText || (op >= 8 && (!last || n > 125))) return false;
      if (in_.size() < head + n) return true;
      const std::string data = in_.substr(head, static_cast<size_t>(n));
      in_.erase(0, head + static_cast<size_t>(n));
      if (op == kClose) {
        *reply += Frame(kClose, data.substr(0, 2));
        return false;
      }
      if (op == kPing) {
        *reply += Frame(kPong, data);
      } else if (op == kText || op == kMore) {
        if ((op == kText) == inside_) return false;
        text_ += data;
        inside_ = !last;
        if (last) texts->push_back(std::exchange(text_, {}));
      } else if (op != kPong) {
        return false;  // (binary: the room server sends none)
      }
    }
  }

 private:
  std::string in_, text_;
  bool inside_ = false;
};

}  // namespace online::room::ws
