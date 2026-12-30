// OpenHoD game API: lists without a fixed limit (api_reads.cpp, api_sense.cpp). A list is given in pages
// of about kListBytes and says where to go on: "next", the "from" to ask for next. (The pipe itself has no limit since
// API 32; a page keeps one answer cheap for the frame that makes it, and older tools read it.)
#pragma once

#include <chrono>
#include <cstdint>
#include <optional>
#include <utility>

#include "api.h"

namespace hod::api {

inline constexpr size_t kListBytes = 40 * 1024;   // (a batch puts the other reads of a frame in the same line)
inline constexpr uint32_t kMaxRows = 65536;        // the entity table's rows: a handle names its row in 16 bits

// A list that fills up to kListBytes; Add says false when v no longer fits (the first always does).
class List {
 public:
  explicit List(size_t used = 0) : bytes_(used) {}   // (used: what another list of the same answer already holds)
  bool Add(json::Value v) {
    const size_t n = json::Dump(v).size() + 1;
    if (list_.size() && bytes_ + n > kListBytes) return false;
    bytes_ += n;
    list_.Push(std::move(v));
    return true;
  }
  json::Value Take() { return std::move(list_); }
  size_t bytes() const { return bytes_; }

 private:
  json::Value list_ = json::Value::Array();
  size_t bytes_ = 0;
};

// The "from" argument (default 0), or nullopt when negative or past 32 bits.
inline std::optional<uint32_t> From(const json::Value& args) {
  const json::Value* v = args.Find("from");
  if (!v) return 0u;
  const int64_t n = v->as_int();
  if (n < 0 || n > 0xFFFFFFFFll) return std::nullopt;
  return static_cast<uint32_t>(n);
}

// The entity table's live entries from index `from` on: fn(index, handle, object) until it answers false.
template <class Fn>
void EachEntity(Ctx& c, uint32_t from, Fn fn) {
  const model::EntityManagerView em = model::EntityManagerOf(*c.m);
  const auto b = em.table_begin(), e = em.table_end();
  if (!b || !e || *e < *b || (*e - *b) % 16 || (*e - *b) / 16 > kMaxRows) return;
  const uint32_t count = (*e - *b) / 16;
  for (uint32_t i = from; i < count; i++) {
    const auto h = model::EntityView(*c.m, *b + 16 * i - 4).handle();   // (as Api_enemies: entry +0 is the handle)
    if (!h || !*h) continue;
    const uint32_t obj = c.m->EntityOf(*h);
    if (obj && !fn(i, *h, obj)) return;
  }
}

// The collision area lists of the stage: fn(area, list) until it answers false. The vector's own size is the bound; a
// word that can't be read (a torn vector) ends it.
template <class Fn>
void EachArea(Ctx& c, Fn fn) {
  const model::StageWorldView w = model::StageWorldOf(*c.m);
  const auto b = w.area_lists(), e = w.area_lists_end();
  if (!b || !e || *e < *b || (*e - *b) % 4 || (*e - *b) / 4 > model::Model::kMaxListed) return;   // (a torn vector)
  for (uint32_t a = 0, n = (*e - *b) / 4; a < n; a++) {
    const auto at = w.area_list(a);
    if (!at) return;
    if (model::IsGuestPtr(*at) && !fn(a, model::CollListView(*c.m, *at))) return;
  }
}

// The collision lock for one read, with the drain's shared wait budget (as shapes takes it).
class CollisionLock {
 public:
  explicit CollisionLock(Ctx& c) : locks_(c.locks) {
    const auto t0 = std::chrono::steady_clock::now();
    on_ = locks_ && locks_->collision_lock && locks_->collision_unlock &&
          locks_->collision_lock(c.collision_wait_left_ms > 0 ? c.collision_wait_left_ms : 0);
    c.collision_wait_left_ms -=
        std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t0).count();
  }
  ~CollisionLock() {
    if (on_) locks_->collision_unlock();
  }
  CollisionLock(const CollisionLock&) = delete;
  CollisionLock& operator=(const CollisionLock&) = delete;
  bool on() const { return on_; }

 private:
  const GameLocks* locks_;
  bool on_ = false;
};

}  // namespace hod::api
