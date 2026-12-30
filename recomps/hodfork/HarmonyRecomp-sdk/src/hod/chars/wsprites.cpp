// OpenHoD: a non-official character's weapon art by its declaration (wsprites.h).
#include "wsprites.h"

#include <atomic>
#include <memory>
#include <mutex>
#include <utility>

#include "chars.h"

namespace hod::chars::wsprites {

uint32_t OfficialIdOf(const Uuid& like) {
  if (like.IsNil()) return 0;
  for (uint32_t n = 1; n <= 16; ++n)
    if (IsOfficialId(n) && ids::OfficialUuid(ids::Kind::Character, n) == like) return n;
  return 0;
}

uint32_t LikeIdFrom(const ids::WeaponSpritesDecl& d, std::string* why) {
  if (!d.has_like) {
    *why = "has no \"like\": ignored";
    return 0;
  }
  const uint32_t id = OfficialIdOf(d.like);
  if (!id) *why = "\"like\" " + ids::Format(d.like) + " is not an official character: ignored";
  return id;
}

namespace {

std::atomic<RunUuidFn> g_run_uuid{nullptr};
std::atomic<SeatFn> g_seat{nullptr};
std::atomic<EquipsLikeFn> g_equips_like{nullptr};
std::mutex g_mu;
std::shared_ptr<const std::map<Uuid, uint32_t>> g_map;

}  // namespace

void SetResolver(RunUuidFn run_uuid, SeatFn seat_of_run, EquipsLikeFn equips_like) {
  g_run_uuid.store(run_uuid, std::memory_order_release);
  g_seat.store(seat_of_run, std::memory_order_release);
  g_equips_like.store(equips_like, std::memory_order_release);
}

void SetMap(std::map<Uuid, uint32_t> like_ids) {
  for (auto it = like_ids.begin(); it != like_ids.end();)  // (only official ids: anything else is the game's own)
    it = IsOfficialId(it->second) ? std::next(it) : like_ids.erase(it);
  auto p = std::make_shared<const std::map<Uuid, uint32_t>>(std::move(like_ids));
  std::lock_guard<std::mutex> lk(g_mu);
  g_map = std::move(p);
}

size_t Count() {
  std::lock_guard<std::mutex> lk(g_mu);
  return g_map ? g_map->size() : 0;
}

uint32_t LikeIdOf(const Uuid& character) {
  std::shared_ptr<const std::map<Uuid, uint32_t>> m;
  {
    std::lock_guard<std::mutex> lk(g_mu);
    m = g_map;
  }
  if (!m) return 0;
  const auto it = m->find(character);
  return it == m->end() ? 0 : it->second;
}

bool LikeOf(const Uuid& character, Uuid* like) {
  const uint32_t id = LikeIdOf(character);
  if (!id) return false;
  *like = ids::OfficialUuid(ids::Kind::Character, id);
  return true;
}

uint32_t SpriteId(uint32_t id) {
  if (id <= 16) return id;  // (a weapon row's columns; 0: none)
  if (!IsRosterId(id)) return 0;  // (no character: its column would be another field of the record)
  const RunUuidFn run_uuid = g_run_uuid.load(std::memory_order_acquire);
  Uuid u;
  if (!run_uuid || !run_uuid(id, &u)) return 0;
  if (const uint32_t like = LikeIdOf(u)) return like;
  const SeatFn seat_of_run = g_seat.load(std::memory_order_acquire);
  if (const uint32_t seat = seat_of_run ? seat_of_run(id) : 0; seat >= kSeatFirst && seat <= kSeatLast) return seat;
  const EquipsLikeFn equips_like = g_equips_like.load(std::memory_order_acquire);
  return equips_like ? equips_like(u) : 0;
}

}  // namespace hod::chars::wsprites
