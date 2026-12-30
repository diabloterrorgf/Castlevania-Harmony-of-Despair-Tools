// OpenHoD online: what a script mod sends to the other PCs, of any size (modmsg.h).

#include "modmsg.h"

#include <algorithm>
#include <utility>

namespace online::game::modmsg {
namespace {

void Put32(std::vector<uint8_t>* out, uint32_t v) {
  for (int s = 24; s >= 0; s -= 8) out->push_back(static_cast<uint8_t>(v >> s));
}
uint32_t Get32(const uint8_t* p) { return uint32_t{p[0]} << 24 | uint32_t{p[1]} << 16 | uint32_t{p[2]} << 8 | p[3]; }

bool NameOk(const char* s, size_t n) {
  if (n < 1 || n > kMaxName) return false;
  return std::all_of(s, s + n, [](char c) {
    return (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '_' || c == '-';
  });
}

constexpr size_t kHead = 12;

}  // namespace

std::vector<uint8_t> Encode(const Message& m) {
  std::vector<uint8_t> out;
  out.reserve(kHead + m.name.size() + m.value.size());
  out.push_back(static_cast<uint8_t>(m.what));
  out.push_back(static_cast<uint8_t>(m.tag >> 8));
  out.push_back(static_cast<uint8_t>(m.tag));
  Put32(&out, m.number);
  Put32(&out, m.stage);
  out.push_back(static_cast<uint8_t>(m.name.size()));
  out.insert(out.end(), m.name.begin(), m.name.end());
  out.insert(out.end(), m.value.begin(), m.value.end());
  return out;
}

bool Decode(const uint8_t* data, size_t size, Message* out) {
  if (size < kHead) return false;
  const uint8_t what = data[0];
  if (what != static_cast<uint8_t>(What::kMessage) && what != static_cast<uint8_t>(What::kValue)) return false;
  Message m;
  m.what = static_cast<What>(what);
  m.tag = static_cast<uint16_t>(data[1] << 8 | data[2]);
  m.number = Get32(data + 3);
  m.stage = Get32(data + 7);
  const size_t name = data[11];
  if (!(m.tag & 0x8000) || size - kHead <= name) return false;  // (a value has at least its type)
  const char* s = reinterpret_cast<const char*>(data + kHead);
  if (m.what == What::kMessage ? (m.number || !m.stage || !NameOk(s, name)) : (name != 0 || m.stage)) return false;
  m.name.assign(s, name);
  m.value.assign(data + kHead + name, data + size);
  *out = std::move(m);
  return true;
}

bool Outbox::Push(std::vector<uint8_t> message) {
  if (!Room() || message.empty() || message.size() > kMaxMessage) return false;
  waiting_.push_back(std::move(message));
  return true;
}

size_t Outbox::PartSize(uint32_t room) const {
  const size_t n = NextSize();
  return OnTheWay() + n <= kWindow && n <= room ? n : 0;
}

bool Outbox::Next(std::vector<uint8_t>* packet, uint32_t room) const {
  const size_t n = PartSize(room);
  if (!n) return false;
  const std::vector<uint8_t>& m = waiting_.front();
  packet->clear();
  packet->reserve(6 + n);
  packet->push_back(kPart);
  packet->push_back(static_cast<uint8_t>((at_ == 0 ? 1 : 0) | (at_ + n == m.size() ? 2 : 0)));
  if (at_ == 0) Put32(packet, static_cast<uint32_t>(m.size()));
  packet->insert(packet->end(), m.begin() + static_cast<ptrdiff_t>(at_), m.begin() + static_cast<ptrdiff_t>(at_ + n));
  return true;
}

void Outbox::Sent(uint64_t now_ms) {
  const size_t n = PartSize(kWindow);
  if (!n) return;
  if (!on_the_way_) heard_ = now_ms;
  on_the_way_ += static_cast<uint32_t>(n);
  at_ += n;
  if (at_ == waiting_.front().size()) waiting_.pop_front(), at_ = 0;
}

void Outbox::Acked(uint32_t bytes, uint64_t now_ms) {
  on_the_way_ -= std::min(bytes, on_the_way_);
  heard_ = now_ms;
}

bool Outbox::Lost(uint64_t now_ms) {
  if (!on_the_way_ || !Past(now_ms, heard_, kLostMs - 1)) return false;
  on_the_way_ = 0;
  if (at_) waiting_.pop_front(), at_ = 0;
  return true;
}

Inbox::Got Inbox::Part(const uint8_t* data, size_t size, std::vector<uint8_t>* message) {
  const auto bad = [&] { return Drop(), Got::kBad; };
  if (size < 1) return bad();
  const uint8_t flags = data[0];
  const bool first = flags & 1, last = flags & 2;
  const size_t head = first ? 5 : 1;
  if (size <= head) return bad();
  const size_t n = size - head;
  new_ += static_cast<uint32_t>(n);  // (counted also when it is refused: the sender's window goes on)
  if (flags > 3 || n > kPartBytes) return bad();
  if (first) {
    coming_.clear();  // (one that has no end is forgotten: its link broke)
    size_ = Get32(data + 1);
    started_ = true;
    if (!size_ || size_ > kMaxMessage) return bad();
  } else if (!started_) {
    return bad();
  }
  if (n > size_ - coming_.size()) return bad();
  coming_.insert(coming_.end(), data + head, data + size);
  if (last != (coming_.size() == size_)) return bad();
  if (!last) return Got::kMore;
  started_ = false;
  *message = std::exchange(coming_, {});
  return Got::kWhole;
}

bool Inbox::Ack(bool now, std::vector<uint8_t>* packet) {
  if (!new_ || (!now && new_ < kAckEvery)) return false;
  packet->clear();
  packet->push_back(kAck);
  Put32(packet, new_);
  new_ = 0;
  return true;
}

void Inbox::NotSaid(const std::vector<uint8_t>& packet) {
  uint32_t bytes = 0;
  if (packet.size() == 5 && ReadAck(packet.data() + 1, 4, &bytes)) new_ += bytes;
}

bool ReadAck(const uint8_t* data, size_t size, uint32_t* bytes) {
  if (size != 4) return false;
  *bytes = Get32(data);
  return true;
}

}  // namespace online::game::modmsg
