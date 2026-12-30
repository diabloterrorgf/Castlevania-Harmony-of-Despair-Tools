// openhod: wide positions that a ported receive hands to a ported decoder (OPENHOD_NETPOS_DESIGN.md §1.5).
//
// Some bosses receive a message by copying its payload into a record inside the object and decode it later (asyu,
// brau, last; the type-15 queues), under the object's own lock. Those records have stock sizes with live fields
// right after them, so the wide position can't be copied in with the record. The ported receive puts it here,
// keyed by the object's guest address and the record field it belongs to, and the ported decoder takes it while
// the record's pending flag (set by the same receive) says the record is fresh. Get() of a key never Put() gives
// nothing: the caller then decodes the stock 16-bit word, so a decoder never reads garbage.
#pragma once

#include <cstdint>
#include <mutex>
#include <optional>
#include <unordered_map>

#include "netpos.h"

namespace hod::net {

class Mailbox {
 public:
  // field: the record's offset in the object (any number that names the slot, e.g. 62536 for asyu's position).
  void Put(uint32_t obj, uint32_t field, NetPos v) {
    std::lock_guard<std::mutex> lock(mu_);
    map_[Key(obj, field)] = v;
  }
  std::optional<NetPos> Get(uint32_t obj, uint32_t field) const {
    std::lock_guard<std::mutex> lock(mu_);
    const auto it = map_.find(Key(obj, field));
    if (it == map_.end()) return std::nullopt;
    return it->second;
  }
  // Forgets every entry of an object (its destructor, or a stage leave).
  void Drop(uint32_t obj) {
    std::lock_guard<std::mutex> lock(mu_);
    for (auto it = map_.begin(); it != map_.end();) it = (uint32_t(it->first >> 32) == obj) ? map_.erase(it) : ++it;
  }
  void Clear() {
    std::lock_guard<std::mutex> lock(mu_);
    map_.clear();
  }

 private:
  static uint64_t Key(uint32_t obj, uint32_t field) { return uint64_t(obj) << 32 | field; }
  mutable std::mutex mu_;
  std::unordered_map<uint64_t, NetPos> map_;
};

// The one mailbox of the game (receives and decoders run on the game's threads).
inline Mailbox& GameMailbox() {
  static Mailbox m;
  return m;
}

}  // namespace hod::net
