// OpenHoD online: R1 H6, the pure part (reltypes.h). No SDK headers.

#include "reltypes.h"

#include <set>

namespace online::game::reltypes {

std::vector<uint8_t> Encode(uint8_t type, const uint8_t* data, size_t len) {
  std::vector<uint8_t> out;
  out.reserve(1 + len);
  out.push_back(type);
  if (data && len) out.insert(out.end(), data, data + len);
  return out;
}

std::vector<uint8_t> EncodeAnnotated(uint8_t type, const uint8_t* data, size_t len,
                                     const std::vector<uint8_t>& trailer) {
  std::vector<uint8_t> out;
  out.reserve(3 + len + trailer.size());
  out.push_back(type);
  out.push_back(static_cast<uint8_t>(len));
  out.push_back(static_cast<uint8_t>(len >> 8));
  if (data && len) out.insert(out.end(), data, data + len);
  out.insert(out.end(), trailer.begin(), trailer.end());
  return out;
}

bool DecodeAnnotated(const uint8_t* wire, size_t size, uint8_t* type, std::vector<uint8_t>* payload,
                     std::vector<uint8_t>* trailer) {
  if (!wire || size < 3) return false;
  const size_t len = wire[1] | (wire[2] << 8);
  if (len > kMaxLen || 3 + len > size) return false;
  *type = wire[0];
  payload->assign(wire + 3, wire + 3 + len);
  trailer->assign(wire + 3 + len, wire + size);
  return true;
}

bool Decode(const uint8_t* wire, size_t size, uint8_t* type, std::vector<uint8_t>* payload) {
  if (!wire || size < 1 || size - 1 > kMaxLen) return false;
  *type = wire[0];
  payload->assign(wire + 1, wire + size);
  return true;
}

bool Queue::Push(Pending p) {
  std::lock_guard lock(mu_);
  const size_t bytes = Bytes(p);
  if (bytes_ + bytes > kQueueBytes) {
    ++dropped_;
    return false;
  }
  bytes_ += bytes;
  q_.push_back(std::move(p));
  return true;
}

void Queue::Drain(const std::function<bool(uint32_t from, uint8_t* id)>& id_of,
                  const std::function<void(uint8_t id, const Pending&)>& deliver) {
  std::deque<Pending> got;
  {
    std::lock_guard lock(mu_);
    got.swap(q_);
    bytes_ = 0;
  }
  std::deque<Pending> keep;
  std::set<uint32_t> held;  // senders with an earlier message kept: later ones wait too (order per sender)
  uint64_t dropped = 0;
  for (auto& p : got) {
    uint8_t id = 0;
    if (!held.count(p.from) && id_of(p.from, &id)) {
      deliver(id, p);
      continue;
    }
    if (++p.waited >= kWaitFrames) {
      ++dropped;
      continue;
    }
    held.insert(p.from);
    keep.push_back(std::move(p));
  }
  std::lock_guard lock(mu_);
  dropped_ += dropped;
  // (kept ones go before what arrived meanwhile: their order is older)
  for (auto it = keep.rbegin(); it != keep.rend(); ++it) {
    bytes_ += Bytes(*it);
    q_.push_front(std::move(*it));
  }
}

void Queue::Clear() {
  std::lock_guard lock(mu_);
  q_.clear();
  bytes_ = 0;
}

uint64_t Queue::Dropped() const {
  std::lock_guard lock(mu_);
  return dropped_;
}

size_t Queue::Size() const {
  std::lock_guard lock(mu_);
  return q_.size();
}

}  // namespace online::game::reltypes
