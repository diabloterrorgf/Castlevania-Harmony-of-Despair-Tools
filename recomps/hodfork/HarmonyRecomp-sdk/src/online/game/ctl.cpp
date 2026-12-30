// OpenHoD online (F7.5): the Mod Loader's control messages between players (ctl.h).

#include "ctl.h"

#include <chrono>
#include <cstdio>
#include <deque>
#include <map>
#include <memory>
#include <mutex>
#include <set>

#include "vnet.h"

namespace online::game::ctl {
namespace {

constexpr char kB64[] = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";

uint64_t SteadyMs() {
  return static_cast<uint64_t>(std::chrono::duration_cast<std::chrono::milliseconds>(
                                   std::chrono::steady_clock::now().time_since_epoch())
                                   .count());
}

int B64Value(char c) {
  if (c >= 'A' && c <= 'Z') return c - 'A';
  if (c >= 'a' && c <= 'z') return c - 'a' + 26;
  if (c >= '0' && c <= '9') return c - '0' + 52;
  if (c == '+') return 62;
  if (c == '/') return 63;
  return -1;
}

bool ParseHex16(const std::string& s, uint64_t* out) {
  if (s.size() != 16) return false;
  uint64_t v = 0;
  for (char c : s) {
    int d;
    if (c >= '0' && c <= '9') d = c - '0';
    else if (c >= 'a' && c <= 'f') d = c - 'a' + 10;
    else if (c >= 'A' && c <= 'F') d = c - 'A' + 10;
    else return false;
    v = (v << 4) | static_cast<uint64_t>(d);
  }
  *out = v;
  return true;
}

struct Item {
  std::vector<uint8_t> data;
  uint64_t queued_ms = 0;
};

struct State {
  std::mutex mu;  // guards everything below; never held while calling to_pipe or vnet
  bool enabled = false;
  std::shared_ptr<std::function<void(const std::string&)>> to_pipe;
  std::map<uint64_t, std::deque<Item>> outbox;  // per destination peer, in order
  size_t outbox_bytes = 0;
  bool code_room = false;
  std::map<uint64_t, size_t> sent, got;  // in a code room: bytes to and from each peer (kMaxCodeRoomTotal)
};

// Whether a message still fits into what a code room allows; counts it then. mu held.
bool Fits(std::map<uint64_t, size_t>* total, uint64_t peer, size_t size) {
  size_t& had = (*total)[peer];
  if (size > kMaxCodeRoomMessage || size > kMaxCodeRoomTotal - had) return false;
  had += size;
  return true;
}

State& S() {
  static State* s = new State();  // never destroyed
  return *s;
}

std::shared_ptr<std::function<void(const std::string&)>> Sink() {
  std::lock_guard lock(S().mu);
  return S().enabled ? S().to_pipe : nullptr;
}

// vnet handler (pump thread): a control message from another member.
void OnMessage(uint32_t src, const uint8_t* data, size_t size) {
  auto sink = Sink();
  if (!sink || !*sink || size == 0 || size > kMaxMessage) return;  // (a loader sends no others)
  uint64_t peer = 0;
  for (const auto& m : vnet::Members())
    if (m.vaddr == src) peer = m.peer_id;
  if (peer == 0 || peer == vnet::SelfId()) return;  // (not a member we know, or our own)
  {
    std::lock_guard lock(S().mu);
    if (S().code_room && !Fits(&S().got, peer, size)) return;  // (a changed game over there: our Mod Loader never gets it)
  }
  (*sink)(Line(peer, data, size));
}

}  // namespace

std::string Base64Encode(const uint8_t* data, size_t size) {
  std::string out;
  out.reserve((size + 2) / 3 * 4);
  size_t i = 0;
  for (; i + 3 <= size; i += 3) {
    const uint32_t v = (uint32_t(data[i]) << 16) | (uint32_t(data[i + 1]) << 8) | data[i + 2];
    out += kB64[(v >> 18) & 63];
    out += kB64[(v >> 12) & 63];
    out += kB64[(v >> 6) & 63];
    out += kB64[v & 63];
  }
  if (size - i == 1) {
    const uint32_t v = uint32_t(data[i]) << 16;
    out += kB64[(v >> 18) & 63];
    out += kB64[(v >> 12) & 63];
    out += "==";
  } else if (size - i == 2) {
    const uint32_t v = (uint32_t(data[i]) << 16) | (uint32_t(data[i + 1]) << 8);
    out += kB64[(v >> 18) & 63];
    out += kB64[(v >> 12) & 63];
    out += kB64[(v >> 6) & 63];
    out += '=';
  }
  return out;
}

bool Base64Decode(const std::string& text, std::vector<uint8_t>* out) {
  out->clear();
  if (text.size() % 4 != 0) return false;
  out->reserve(text.size() / 4 * 3);
  for (size_t i = 0; i < text.size(); i += 4) {
    const bool last = i + 4 == text.size();
    int v[4];
    int pad = 0;
    for (int k = 0; k < 4; ++k) {
      const char c = text[i + k];
      if (c == '=' && last && k >= 2) {
        v[k] = 0;
        ++pad;
        continue;
      }
      if (pad) return false;  // a character after '='
      v[k] = B64Value(c);
      if (v[k] < 0) return false;
    }
    const uint32_t w = (uint32_t(v[0]) << 18) | (uint32_t(v[1]) << 12) | (uint32_t(v[2]) << 6) | uint32_t(v[3]);
    out->push_back(static_cast<uint8_t>(w >> 16));
    if (pad < 2) out->push_back(static_cast<uint8_t>(w >> 8));
    if (pad < 1) out->push_back(static_cast<uint8_t>(w));
    // Canonical only: the bits '=' stands in for are zero.
    if ((pad == 2 && (w & 0xFFFF)) || (pad == 1 && (w & 0xFF))) return false;
  }
  return true;
}

std::string Hex16(uint64_t peer) {
  char buf[17];
  std::snprintf(buf, sizeof(buf), "%016llx", static_cast<unsigned long long>(peer));
  return buf;
}

bool ParseAddressed(const std::string& value, std::string* to, std::vector<uint8_t>* data) {
  const size_t colon = value.find(':');
  if (colon == std::string::npos) return false;
  std::string dest = value.substr(0, colon);
  if (dest != "all") {
    uint64_t peer = 0;
    if (!ParseHex16(dest, &peer)) return false;
    dest = Hex16(peer);
  }
  if (!Base64Decode(value.substr(colon + 1), data)) return false;
  *to = dest;
  return true;
}

std::string Line(uint64_t from, const uint8_t* data, size_t size) {
  return "{\"ctl\": \"" + Hex16(from) + ":" + Base64Encode(data, size) + "\"}";
}

std::string FailLine(const std::string& to, const std::string& why) {
  return "{\"ctlfail\": \"" + to + "\"" + (why.empty() ? std::string() : ", \"why\": \"" + why + "\"") + "}";
}

void Enable(std::function<void(const std::string& line)> to_pipe, bool code_room) {
  {
    std::lock_guard lock(S().mu);
    S().to_pipe = std::make_shared<std::function<void(const std::string&)>>(std::move(to_pipe));
    S().enabled = true;
    S().code_room = code_room;
    S().sent.clear();
    S().got.clear();
  }
  vnet::SetAppHandler(vnet::kChannelControl, OnMessage);
}

void Disable() {
  vnet::SetAppHandler(vnet::kChannelControl, nullptr);
  std::lock_guard lock(S().mu);
  S().enabled = false;
  S().to_pipe.reset();
  S().outbox.clear();
  S().outbox_bytes = 0;
}

bool Queue(const std::string& value, std::string* why) {
  std::string to;
  std::vector<uint8_t> data;
  if (!ParseAddressed(value, &to, &data)) {
    *why = "not \"<peer>:<base64>\"";
    return false;
  }
  if (data.empty() || data.size() > kMaxMessage) {
    *why = "a message must be 1 to " + std::to_string(kMaxMessage) + " bytes";
    return false;
  }
  std::vector<uint64_t> dests;
  const uint64_t self = vnet::SelfId();
  if (to == "all") {
    for (const auto& m : vnet::Members())
      if (m.online && m.peer_id != self) dests.push_back(m.peer_id);
    if (dests.empty()) return true;  // nobody else: nothing to send
  } else {
    uint64_t peer = 0;
    ParseHex16(to, &peer);
    if (peer == self) {
      *why = "not to ourselves";
      return false;
    }
    dests.push_back(peer);
  }
  const uint64_t now = SteadyMs();
  std::lock_guard lock(S().mu);
  if (!S().enabled) {
    *why = "online is not up";
    return false;
  }
  if (S().outbox_bytes + data.size() * dests.size() > kMaxOutbox) {
    *why = "outbox full";
    return false;
  }
  if (S().code_room) {
    for (uint64_t d : dests)
      if (data.size() > kMaxCodeRoomMessage || data.size() > kMaxCodeRoomTotal - S().sent[d]) {
        *why = kCodeRoom;  // (for "all": nobody gets it, so that nobody has half)
        return false;
      }
    for (uint64_t d : dests) S().sent[d] += data.size();
  }
  for (uint64_t d : dests) {
    S().outbox[d].push_back(Item{data, now});
    S().outbox_bytes += data.size();
  }
  return true;
}

void Flush(uint64_t now_ms) {
  if (now_ms == 0) now_ms = SteadyMs();
  // Each destination's head is tried in order; the lock is dropped around vnet calls.
  std::map<uint64_t, uint32_t> route;  // peer -> address (0: a member that is offline now)
  std::set<uint64_t> stuck;            // peers whose head could not go in this pass
  bool known_any = false;
  std::vector<std::string> failed;
  for (;;) {
    uint64_t peer = 0;
    std::vector<uint8_t> head;
    uint64_t queued = 0;
    {
      std::lock_guard lock(S().mu);
      if (!S().enabled) return;
      auto it = S().outbox.begin();
      while (it != S().outbox.end() && (it->second.empty() || stuck.count(it->first))) ++it;
      if (it == S().outbox.end()) break;
      peer = it->first;
      head = it->second.front().data;
      queued = it->second.front().queued_ms;
    }
    if (!known_any) {
      for (const auto& m : vnet::Members()) route[m.peer_id] = m.online ? m.vaddr : 0;
      known_any = true;
    }
    const auto r = route.find(peer);
    const bool member = r != route.end();
    bool sent = false, drop = false;
    if (!member) {
      drop = true;  // not in this session (left before it joined, or a wrong id)
    } else if (r->second != 0 && vnet::SendApp(vnet::kChannelControl, r->second, head.data(), head.size())) {
      sent = true;
    } else if (now_ms - queued >= kGiveUpMs) {
      drop = true;
    }
    std::lock_guard lock(S().mu);
    auto it = S().outbox.find(peer);
    if (it == S().outbox.end() || it->second.empty()) continue;  // (Disable ran meanwhile)
    if (sent || drop) {
      S().outbox_bytes -= it->second.front().data.size();
      it->second.pop_front();
      if (drop) {
        // The rest for this peer can't keep its order: drop it all, report once.
        for (auto& rest : it->second) S().outbox_bytes -= rest.data.size();
        S().outbox.erase(it);
        failed.push_back(Hex16(peer));
      } else if (it->second.empty()) {
        S().outbox.erase(it);
      }
    } else {
      stuck.insert(peer);  // the next Flush tries again
    }
  }
  if (failed.empty()) return;
  auto sink = Sink();
  if (sink && *sink)
    for (const auto& f : failed) (*sink)(FailLine(f));
}

size_t OutboxBytes() {
  std::lock_guard lock(S().mu);
  return S().outbox_bytes;
}

}  // namespace online::game::ctl
