// OpenHoD game API 18: what the game gave (T-sense-fork-field-items; HoD Map Editor docs/research/OPENHOD_GAME_API.md
// §4.5, ITEM_EVENTS_RE.md §3). Every item a player gets goes through one message, 260, whose sender is the thing that
// gave it: a field item that was touched (sub_82374ED0), a chest (sub_823A8F78, and its net replay sub_823A9B20 on the
// other machines), an absorbed glyph or soul. The message post hook (src/hod/levelevents, subscribed only while the API
// is armed) notes them here; items.gives and items.chests read them. The chest itself never keeps the item it gave.
//
// Header only: no game, bus or SDK types. Threads: Note on any game worker, the reads on the drain; one small lock.
#pragma once

#include <cstdint>
#include <deque>
#include <mutex>
#include <optional>
#include <vector>

namespace hod::api::model {
class Model;
}

namespace hod::api::gives {

// The message (ITEM_EVENTS_RE.md §3.1): +4 the id, +8 the sender's handle, +12 the player's handle, +20 the item id,
// +24 u8 used at once instead of going to the inventory
inline constexpr uint32_t kMessage = 260;
inline constexpr uint32_t kMessageMask = 0x7FFFFFFF;   // (the game masks bit 31 of the id off when it reads it)
inline constexpr uint32_t kOffSource = 8, kOffTarget = 12, kOffItem = 20, kOffInstant = 24;

struct Give {
  uint64_t seq = 0;   // from 1, this run of the game
  uint32_t source = 0, target = 0, item = 0;
  bool instant = false;
  bool chest = false;   // the sender was a treasure chest when it gave
};

// The last kMax gives of the stage run (a new stage run starts empty; the numbers go on).
class Log {
 public:
  static constexpr size_t kMax = 256;

  void Note(Give g) {
    std::lock_guard<std::mutex> lock(mu_);
    g.seq = ++seq_;
    if (g.chest) {   // (apart from the others: many pickups never push a chest's out)
      chests_.push_back(g);
      if (chests_.size() > kMax) chests_.pop_front();
    }
    all_.push_back(g);
    if (all_.size() > kMax) all_.pop_front();
  }
  void StageEnter() {
    std::lock_guard<std::mutex> lock(mu_);
    all_.clear();
    chests_.clear();
  }
  // Those numbered above since, oldest first; *seq the newest number (0: none yet this run of the game).
  std::vector<Give> Since(uint64_t since, uint64_t* seq) const {
    std::lock_guard<std::mutex> lock(mu_);
    std::vector<Give> out;
    for (const Give& g : all_)
      if (g.seq > since) out.push_back(g);
    *seq = seq_;
    return out;
  }
  std::optional<Give> OfChest(uint32_t handle) const {
    std::lock_guard<std::mutex> lock(mu_);
    for (auto it = chests_.rbegin(); it != chests_.rend(); ++it)
      if (it->source == handle) return *it;
    return std::nullopt;
  }

 private:
  mutable std::mutex mu_;
  uint64_t seq_ = 0;
  std::deque<Give> all_, chests_;
};

inline Log& Get() {
  static Log log;
  return log;
}

// The message at msg, if it is a give: noted (api_reads.cpp; reads only).
void NoteMessage(const model::Model& m, uint32_t msg);

}  // namespace hod::api::gives
